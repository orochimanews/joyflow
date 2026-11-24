"""Read user-editable TOML profiles from ``data/<profile>/``.

Files are the source of truth. The UI never rewrites ``actions.toml`` or
``gamepad.toml``: it only reads them and offers to open them in the default
editor. Invalid entries are reported, never silently applied.
"""

from __future__ import annotations

import logging
import re
import shutil
import tomllib
from pathlib import Path
from typing import Any

from joyflow.domain.buttons import (
    BUTTON_NAMES,
    normalize_input,
)
from joyflow.domain.commands import ANALOG_COMMANDS, parse_commands
from joyflow.domain.profile import (
    GLOBAL_MODE,
    ActionDef,
    GamepadMapping,
    ProfileDef,
    infer_trigger,
    validate_action_trigger,
    validate_analog_commands,
)
from joyflow.paths import default_profiles_dir

LOGGER = logging.getLogger("joyflow.profiles")

NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,32}$")
RESERVED_NAMES = {"logs", "assets", "node_modules", "__pycache__", "dist", "build"}
AXIS_KEYS = {"left_x", "left_y", "right_x", "right_y", "lt", "rt"}


class ProfileError(ValueError):
    pass


def _read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    if not isinstance(data, dict):
        raise ValueError("le fichier TOML doit contenir une table")
    return data


def _as_int(value: Any, default: int, *, minimum: int = 0, maximum: int = 64) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(minimum, min(maximum, int(value)))


class ProfileStore:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    # -- discovery ----------------------------------------------------
    def ensure_defaults(self) -> None:
        """Seed ``data/afirst`` from bundled resources when no profile exists."""
        if any(self.list_names()):
            return
        source = default_profiles_dir() / "afirst"
        if not source.exists():
            LOGGER.warning("Bundled default profile is missing: %s", source)
            return
        target = self.data_dir / "afirst"
        try:
            shutil.copytree(source, target)
            LOGGER.info("Created default profile at %s", target)
        except OSError:
            LOGGER.exception("Unable to create default profile at %s", target)

    def list_names(self) -> list[str]:
        if not self.data_dir.exists():
            return []
        names: list[str] = []
        for entry in sorted(self.data_dir.iterdir(), key=lambda item: item.name.lower()):
            if not entry.is_dir() or entry.name.lower() in RESERVED_NAMES or entry.name.startswith("."):
                continue
            if (entry / "profile.toml").exists() or (entry / "actions.toml").exists():
                names.append(entry.name)
        return names

    def exists(self, name: str) -> bool:
        if not NAME_RE.fullmatch(name) or name.lower() in RESERVED_NAMES:
            return False
        folder = self.data_dir / name
        return folder.is_dir() and ((folder / "profile.toml").exists() or (folder / "actions.toml").exists())

    # -- loading ------------------------------------------------------
    def load(self, name: str) -> ProfileDef:
        """Load a profile, collecting validation errors instead of raising."""
        if not NAME_RE.fullmatch(name):
            return ProfileDef(
                name=name,
                directory=name,
                errors=(f"Nom de profil invalide : '{name}'",),
                fatal=True,
            )
        folder = self.data_dir / name
        errors: list[str] = []
        warnings: list[str] = []

        profile_data: dict[str, Any] = {}
        profile_path = folder / "profile.toml"
        if profile_path.exists():
            try:
                profile_data = _read_toml(profile_path)
            except (OSError, tomllib.TOMLDecodeError, ValueError) as exc:
                errors.append(f"profile.toml illisible : {exc}")
        else:
            warnings.append("profile.toml absent, valeurs par défaut utilisées")

        default_mode = str(profile_data.get("default_mode", "desktop")).strip() or "desktop"
        raw_modes = profile_data.get("modes", ["desktop"])
        modes: list[str] = []
        if isinstance(raw_modes, list):
            for mode in raw_modes:
                if isinstance(mode, str) and mode.strip() and mode.strip() not in modes:
                    modes.append(mode.strip())
        if not modes:
            modes = [default_mode]
            warnings.append("Aucun mode valide, mode 'desktop' utilisé")
        if default_mode not in modes:
            modes.insert(0, default_mode)
            warnings.append(f"Le mode par défaut '{default_mode}' a été ajouté à la liste")

        description = str(profile_data.get("description", "") or "")

        actions: list[ActionDef] = []
        fatal = False
        actions_path = folder / "actions.toml"
        if not actions_path.exists():
            errors.append("actions.toml est absent : aucune action ne sera exécutée")
            fatal = True
        else:
            try:
                actions_data = _read_toml(actions_path)
            except (OSError, tomllib.TOMLDecodeError, ValueError) as exc:
                errors.append(f"actions.toml illisible : {exc}")
                fatal = True
                actions_data = {}
            raw_actions = actions_data.get("action", [])
            if not isinstance(raw_actions, list):
                errors.append("actions.toml doit contenir des blocs [[action]]")
                fatal = True
                raw_actions = []

            seen: set[str] = set()
            for index, raw_action in enumerate(raw_actions, start=1):
                action, action_errors, action_warnings = self._parse_action(
                    raw_action,
                    index=index,
                    modes=modes,
                    default_mode=default_mode,
                )
                warnings.extend(action_warnings)
                if action is None:
                    errors.extend(action_errors)
                    continue
                if action.name in seen:
                    errors.append(f"Action dupliquée '{action.name}' (bloc {index}) ignorée")
                    continue
                seen.add(action.name)
                actions.append(action)
                errors.extend(f"{action.name} : {message}" for message in action_errors)
                warnings.extend(f"{action.name} : {message}" for message in action_warnings)

        mapping, mapping_errors, mapping_warnings = self._parse_mapping(folder)
        warnings.extend(mapping_warnings)
        errors.extend(mapping_errors)

        return ProfileDef(
            name=name,
            directory=name,
            description=description,
            default_mode=default_mode,
            modes=tuple(modes),
            actions=tuple(actions),
            mapping=mapping,
            errors=tuple(errors),
            warnings=tuple(warnings),
            fatal=fatal,
        )

    def _parse_action(
        self,
        raw_action: Any,
        *,
        index: int,
        modes: list[str],
        default_mode: str,
    ) -> tuple[ActionDef | None, list[str], list[str]]:
        errors: list[str] = []
        warnings: list[str] = []
        if not isinstance(raw_action, dict):
            return None, [f"Bloc action {index} invalide (table attendue)"], warnings

        name = str(raw_action.get("name", "")).strip()
        if not name:
            return None, [f"Action {index} sans nom"], warnings

        raw_mode = raw_action.get("mode", default_mode)
        mode = str(raw_mode).strip() if raw_mode is not None else default_mode
        if not mode:
            mode = default_mode
        if mode != GLOBAL_MODE and mode not in modes:
            modes.append(mode)
            warnings.append(f"Mode '{mode}' ajouté automatiquement à la liste des modes")

        raw_button = str(raw_action.get("button", "")).strip()
        if not raw_button:
            return None, [f"Action '{name}' : champ 'button' obligatoire"], warnings
        try:
            source = normalize_input(raw_button)
        except KeyError:
            return None, [f"Action '{name}' : entrée inconnue '{raw_button}'"], warnings

        raw_trigger = raw_action.get("trigger")
        trigger_text = str(raw_trigger).strip().lower() if raw_trigger is not None else ""
        trigger = infer_trigger(source, trigger_text or None)
        trigger_errors = validate_action_trigger(source, trigger)
        errors.extend(f"Action '{name}' : {message}" for message in trigger_errors)

        raw_commands = raw_action.get("commands", [])
        if not isinstance(raw_commands, list) or not raw_commands:
            return None, [f"Action '{name}' : 'commands' doit être une liste non vide"], warnings
        calls, command_errors = parse_commands(raw_commands)
        errors.extend(f"Action '{name}' : {message}" for message in command_errors)

        if trigger == "analog":
            errors.extend(f"Action '{name}' : {message}" for message in validate_analog_commands(calls))
        else:
            for call in calls:
                if call.name in ANALOG_COMMANDS:
                    errors.append(
                        f"Action '{name}' : la commande '{call.name}' est réservée à "
                        f"trigger = \"analog\""
                    )

        repeat_ms = _as_int(raw_action.get("repeat_ms", 130), 130, minimum=30, maximum=5000)
        label = str(raw_action.get("label", "") or "")
        enabled = raw_action.get("enabled", True)
        if not isinstance(enabled, bool):
            errors.append(f"Action '{name}' : 'enabled' doit être true ou false")
            enabled = True

        action = ActionDef(
            name=name,
            mode=mode,
            source=source,
            trigger=trigger,
            commands=tuple(calls),
            raw_commands=tuple(str(item) for item in raw_commands),
            label=label,
            repeat_ms=repeat_ms,
            enabled=enabled,
            errors=tuple(errors),
            warnings=tuple(warnings),
        )
        return action, errors, warnings

    def _parse_mapping(
        self,
        folder: Path,
    ) -> tuple[GamepadMapping, list[str], list[str]]:
        errors: list[str] = []
        warnings: list[str] = []
        path = folder / "gamepad.toml"
        if not path.exists():
            warnings.append("gamepad.toml absent : mapping Xbox standard utilisé")
            return GamepadMapping(), errors, warnings
        try:
            data = _read_toml(path)
        except (OSError, tomllib.TOMLDecodeError, ValueError) as exc:
            errors.append(f"gamepad.toml illisible : {exc}")
            return GamepadMapping(), errors, warnings

        defaults = GamepadMapping()
        device = data.get("device", {}) if isinstance(data.get("device"), dict) else {}
        buttons = dict(defaults.buttons)
        raw_buttons = data.get("buttons", {})
        if isinstance(raw_buttons, dict):
            for raw_name, raw_index in raw_buttons.items():
                try:
                    canonical = normalize_input(str(raw_name))
                except KeyError:
                    errors.append(f"gamepad.toml : bouton inconnu '{raw_name}'")
                    continue
                if canonical not in BUTTON_NAMES:
                    errors.append(f"gamepad.toml : '{canonical}' n'est pas un bouton numérique")
                    continue
                buttons[canonical] = _as_int(raw_index, buttons.get(canonical, 0))
        else:
            errors.append("gamepad.toml : [buttons] doit être une table")

        axes = dict(defaults.axes)
        raw_axes = data.get("axes", {})
        if isinstance(raw_axes, dict):
            for key, raw_index in raw_axes.items():
                if key not in AXIS_KEYS:
                    errors.append(f"gamepad.toml : axe inconnu '{key}'")
                    continue
                axes[key] = _as_int(raw_index, axes.get(key, 0), minimum=0, maximum=15)
        else:
            errors.append("gamepad.toml : [axes] doit être une table")

        invert: set[str] = set()
        raw_invert = data.get("invert", {})
        if isinstance(raw_invert, dict):
            for key, value in raw_invert.items():
                if key in AXIS_KEYS and value is True:
                    invert.add(key)
        raw_triggers = data.get("triggers", {})
        if not isinstance(raw_triggers, dict):
            raw_triggers = {}
        raw_min = raw_triggers.get("raw_min", defaults.trigger_raw_min)
        try:
            trigger_min = float(raw_min)
        except (TypeError, ValueError):
            trigger_min = defaults.trigger_raw_min
            errors.append("gamepad.toml : triggers.raw_min doit être un nombre")
        trigger_min = max(-1.0, min(0.0, trigger_min))
        threshold = raw_triggers.get("threshold", defaults.trigger_threshold)
        try:
            trigger_threshold = float(threshold)
        except (TypeError, ValueError):
            trigger_threshold = defaults.trigger_threshold
            errors.append("gamepad.toml : triggers.threshold doit être un nombre")
        trigger_threshold = max(0.05, min(0.95, trigger_threshold))

        raw_hat = data.get("hat", {})
        hat_index = _as_int(raw_hat.get("index", 0) if isinstance(raw_hat, dict) else 0, 0, maximum=7)

        mapping = GamepadMapping(
            device_index=_as_int(device.get("index", 0), 0, maximum=7),
            device_name=str(device.get("name", "") or ""),
            buttons=buttons,
            hat_index=hat_index,
            axes=axes,
            invert_axes=frozenset(invert),
            trigger_raw_min=trigger_min,
            trigger_threshold=trigger_threshold,
        )
        return mapping, errors, warnings

    # -- management ---------------------------------------------------
    def summarize(self, name: str, *, active: bool, log_errors: bool = False) -> dict[str, Any]:
        profile = self.load(name)
        if log_errors and (profile.errors or profile.warnings):
            LOGGER.warning("Profile %s loaded with %s errors", name, len(profile.errors))
        return {
            "name": name,
            "description": profile.description,
            "default_mode": profile.default_mode,
            "modes": list(profile.modes),
            "action_count": len(profile.actions),
            "error_count": len(profile.errors),
            "warning_count": len(profile.warnings),
            "active": active,
            "fatal": profile.fatal,
        }

    def create(self, name: str, from_profile: str = "afirst") -> ProfileDef:
        name = name.strip()
        if not NAME_RE.fullmatch(name) or name.lower() in RESERVED_NAMES:
            raise ProfileError(
                "Nom invalide : 1 à 32 caractères (lettres, chiffres, '-' ou '_')."
            )
        target = self.data_dir / name
        if target.exists():
            raise ProfileError(f"Le profil '{name}' existe déjà.")
        source = self.data_dir / from_profile
        if not source.exists():
            candidate = default_profiles_dir() / from_profile
            source = candidate if candidate.exists() else default_profiles_dir() / "afirst"
        if not source.exists():
            raise ProfileError("Profil modèle introuvable dans les ressources de l'application.")
        try:
            shutil.copytree(source, target)
        except OSError as exc:
            raise ProfileError(f"Impossible de créer le profil : {exc}") from exc
        LOGGER.info("Profile created: %s (from %s)", name, source)
        return self.load(name)

    def delete(self, name: str) -> None:
        if name.lower() in {"afirst", *RESERVED_NAMES}:
            raise ProfileError("Ce profil ne peut pas être supprimé.")
        folder = self.data_dir / name
        if not folder.is_dir() or not NAME_RE.fullmatch(name):
            raise ProfileError(f"Profil introuvable : '{name}'.")
        try:
            shutil.rmtree(folder)
        except OSError as exc:
            raise ProfileError(f"Impossible de supprimer le profil : {exc}") from exc
        LOGGER.info("Profile deleted: %s", name)

    def open_folder(self, name: str) -> Path:
        folder = self.data_dir / name
        if not folder.is_dir():
            raise ProfileError(f"Profil introuvable : '{name}'.")
        return folder


def validate_profile_name(name: str) -> str:
    cleaned = name.strip()
    if not NAME_RE.fullmatch(cleaned) or cleaned.lower() in RESERVED_NAMES:
        raise ProfileError("Nom invalide : 1 à 32 caractères (lettres, chiffres, '-' ou '_').")
    return cleaned
