"""Command registry and parser for the small Joyflow command DSL.

Profile files store commands as readable strings::

    commands = ['click(button="left")', 'sleep(ms=120)', 'mode(name="grid")']

The parser is deliberately strict: unknown commands, unknown parameters,
wrong types and out-of-range values produce explicit errors. This keeps TOML
typos visible instead of silently doing nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

ParamType = Literal["int", "float", "str", "bool"]


class CommandError(ValueError):
    """Raised when a command string is invalid."""


@dataclass(frozen=True)
class ParamSpec:
    name: str
    type: ParamType
    description: str
    default: Any = None
    required: bool = False
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] = ()

    def coerce(self, value: Any) -> Any:
        if self.type == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                raise CommandError(f"parameter '{self.name}' expects an integer")
            coerced: Any = value
        elif self.type == "float":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise CommandError(f"parameter '{self.name}' expects a number")
            coerced = float(value)
        elif self.type == "bool":
            if not isinstance(value, bool):
                raise CommandError(f"parameter '{self.name}' expects true or false")
            coerced = value
        else:
            if not isinstance(value, str):
                raise CommandError(f"parameter '{self.name}' expects a quoted string")
            coerced = value

        if self.choices and str(coerced) not in self.choices:
            allowed = ", ".join(self.choices)
            raise CommandError(f"parameter '{self.name}' must be one of: {allowed}")
        if isinstance(coerced, (int, float)) and not isinstance(coerced, bool):
            if self.minimum is not None and coerced < self.minimum:
                raise CommandError(f"parameter '{self.name}' must be >= {self.minimum}")
            if self.maximum is not None and coerced > self.maximum:
                raise CommandError(f"parameter '{self.name}' must be <= {self.maximum}")
        return coerced


@dataclass(frozen=True)
class CommandSpec:
    name: str
    summary: str
    category: str
    example: str
    params: tuple[ParamSpec, ...] = ()
    analog: bool = False

    def defaults(self) -> dict[str, Any]:
        return {p.name: p.default for p in self.params if p.default is not None}


@dataclass(frozen=True)
class CommandCall:
    name: str
    params: dict[str, Any] = field(default_factory=dict)
    raw: str = ""

    def get(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)


def _p(
    name: str,
    type_: ParamType,
    description: str,
    default: Any = None,
    *,
    required: bool = False,
    minimum: float | None = None,
    maximum: float | None = None,
    choices: tuple[str, ...] = (),
) -> ParamSpec:
    return ParamSpec(
        name=name,
        type=type_,
        description=description,
        default=default,
        required=required,
        minimum=minimum,
        maximum=maximum,
        choices=choices,
    )


_BUTTON_CHOICES = ("left", "middle", "right")

COMMANDS: dict[str, CommandSpec] = {
    "click": CommandSpec(
        name="click",
        summary="Clic souris (un ou plusieurs coups).",
        category="mouse",
        example='click(button="left", count=1)',
        params=(
            _p("button", "str", "Bouton de la souris.", "left", choices=_BUTTON_CHOICES),
            _p("count", "int", "Nombre de clics.", 1, minimum=1, maximum=5),
            _p("interval", "int", "Délai entre deux clics (ms).", 60, minimum=0, maximum=500),
        ),
    ),
    "down": CommandSpec(
        name="down",
        summary="Maintient un bouton de la souris enfoncé.",
        category="mouse",
        example='down(button="left")',
        params=(_p("button", "str", "Bouton de la souris.", "left", choices=_BUTTON_CHOICES),),
    ),
    "up": CommandSpec(
        name="up",
        summary="Relâche un bouton de la souris.",
        category="mouse",
        example='up(button="left")',
        params=(_p("button", "str", "Bouton de la souris.", "left", choices=_BUTTON_CHOICES),),
    ),
    "drag": CommandSpec(
        name="drag",
        summary="Active ou coupe le glisser-déposer (maintien du bouton gauche).",
        category="mouse",
        example="drag()",
    ),
    "move": CommandSpec(
        name="move",
        summary="Déplace le curseur avec un stick (commande analogique).",
        category="cursor",
        example='move(speed=1150, curve=1.7, deadzone=0.16)',
        analog=True,
        params=(
            _p("speed", "float", "Vitesse maximale en pixels/seconde.", 1150, minimum=100, maximum=6000),
            _p("curve", "float", "Exposant de la courbe (1 = linéaire, 2 = précis au centre).", 1.7, minimum=0.5, maximum=4.0),
            _p("deadzone", "float", "Zone morte radiale du stick.", 0.16, minimum=0.0, maximum=0.6),
            _p("accel", "float", "Lissage de la vitesse (0 = instantané, 1 = très doux). L'arrêt au relâchement du stick reste toujours instantané.", 0.08, minimum=0.0, maximum=1.0),
            _p("vertical_scale", "float", "Multiplicateur vertical.", 1.0, minimum=0.2, maximum=2.0),
            _p("invert_x", "bool", "Inverse l'axe horizontal.", False),
            _p("invert_y", "bool", "Inverse l'axe vertical.", False),
        ),
    ),
    "scroll": CommandSpec(
        name="scroll",
        summary="Fait défiler avec un stick (commande analogique).",
        category="cursor",
        example="scroll(amount=9, curve=1.8)",
        analog=True,
        params=(
            _p("amount", "float", "Crans de molette par seconde à pleine inclinaison.", 9.0, minimum=1.0, maximum=200.0),
            _p("curve", "float", "Exposant de la courbe.", 1.8, minimum=0.5, maximum=4.0),
            _p("deadzone", "float", "Zone morte radiale du stick.", 0.18, minimum=0.0, maximum=0.6),
            _p("invert", "bool", "Inverse le sens de défilement.", False),
        ),
    ),
    "stick_arrows": CommandSpec(
        name="stick_arrows",
        summary="Répète les flèches gauche/droite avec l'axe horizontal d'un stick (commande analogique).",
        category="keyboard",
        example='stick_arrows(deadzone=0.2, rate=6)',
        analog=True,
        params=(
            _p("rate", "float", "Pressions de flèche par seconde à pleine inclinaison.", 6.0, minimum=1.0, maximum=60.0),
            _p("deadzone", "float", "Zone morte radiale du stick.", 0.18, minimum=0.0, maximum=0.6),
            _p("invert", "bool", "Inverse gauche et droite.", False),
        ),
    ),
    "scroll_steps": CommandSpec(
        name="scroll_steps",
        summary="Fait défiler d'un nombre fixe de crans.",
        category="cursor",
        example="scroll_steps(amount=3)",
        params=(_p("amount", "int", "Crans, positif = haut.", 3, minimum=-20, maximum=20),),
    ),
    "jump": CommandSpec(
        name="jump",
        summary="Place le curseur à des coordonnées absolues de l'écran (saut instantané).",
        category="cursor",
        example="jump(x=960, y=540)",
        params=(
            _p("x", "int", "Coordonnée horizontale en pixels (0 = bord gauche).", required=True, minimum=-32768, maximum=32768),
            _p("y", "int", "Coordonnée verticale en pixels (0 = bord haut).", required=True, minimum=-32768, maximum=32768),
        ),
    ),
    "tobii": CommandSpec(
        name="tobii",
        summary="Déplace le curseur à l'endroit regardé via Tobii Eye Tracker.",
        category="cursor",
        example="tobii()",
        params=(
            _p(
                "timeout",
                "int",
                "Délai maximal d'attente d'un point de regard en ms (défaut : settings.toml).",
                None,
                minimum=20,
                maximum=2000,
            ),
            _p(
                "clamp",
                "bool",
                "Limite les coordonnées à l'écran (défaut : settings.toml).",
                None,
            ),
        ),
    ),
    "tobii_coords": CommandSpec(
        name="tobii_coords",
        summary="Récupère les coordonnées du regard Tobii sans déplacer le curseur.",
        category="cursor",
        example="tobii_coords()",
        params=(
            _p(
                "timeout",
                "int",
                "Délai maximal d'attente d'un point de regard en ms (défaut : settings.toml).",
                None,
                minimum=20,
                maximum=2000,
            ),
            _p(
                "clamp",
                "bool",
                "Limite les coordonnées à l'écran (défaut : settings.toml).",
                None,
            ),
            _p(
                "log",
                "bool",
                "Journalise les coordonnées récupérées.",
                True,
            ),
        ),
    ),
    "key": CommandSpec(
        name="key",
        summary="Appuie sur une touche ou un raccourci clavier.",
        category="keyboard",
        example='key(keys="ctrl+shift+esc")',
        params=(
            _p(
                "keys",
                "str",
                "Touches séparées par '+'. Noms pynput (ctrl, alt, shift, win, enter, esc, f1...).",
                required=True,
            ),
        ),
    ),
    "text": CommandSpec(
        name="text",
        summary="Tape un texte dans la fenêtre active.",
        category="keyboard",
        example='text(value="Bonjour")',
        params=(_p("value", "str", "Texte à taper.", required=True),),
    ),
    "erase_word": CommandSpec(
        name="erase_word",
        summary="Efface le dernier mot avec Ctrl+Retour arrière.",
        category="keyboard",
        example="erase_word(count=1)",
        params=(
            _p(
                "count",
                "int",
                "Nombre de mots à effacer.",
                1,
                minimum=1,
                maximum=20,
            ),
        ),
    ),
    "write": CommandSpec(
        name="write",
        summary=(
            "Écrit un élément d'une liste cyclique : rappuyer remplace "
            "l'élément sélectionné, une autre touche le valide."
        ),
        category="keyboard",
        example='write(value="a b c d")',
        params=(
            _p(
                "value",
                "str",
                "Éléments (lettres ou mots) séparés par `sep`.",
                required=True,
            ),
            _p("sep", "str", "Séparateur entre les éléments.", " "),
        ),
    ),
    "words": CommandSpec(
        name="words",
        summary="Affiche ou masque le panneau de mots et phrases à copier.",
        category="keyboard",
        example='words(value="toggle")',
        params=(
            _p("value", "str", "Action à appliquer.", "toggle", choices=("toggle", "on", "off")),
            # Default None: the placement of [words] in data/settings.toml
            # applies unless the command gives its own position.
            _p("position", "str", "Placement à l'écran (défaut : réglage settings.toml).", None, choices=("center", "bottom", "top", "left", "right")),
        ),
    ),
    "keyboard": CommandSpec(
        name="keyboard",
        summary="Affiche ou masque le clavier virtuel (touches cliquables au curseur).",
        category="keyboard",
        example='keyboard(value="toggle")',
        params=(
            _p("value", "str", "Action à appliquer.", "toggle", choices=("toggle", "on", "off")),
            _p("layout", "str", "Disposition des touches.", "azerty", choices=("azerty", "qwerty")),
            _p("scale", "float", "Taille du clavier (1 = grand par défaut).", 1.0, minimum=0.5, maximum=2.0),
            # Default None: the placement of [keyboard] in data/settings.toml
            # applies unless the command gives its own position.
            _p("position", "str", "Placement à l'écran (défaut : réglage settings.toml).", None, choices=("center", "bottom", "top", "left", "right")),
        ),
    ),
    "sleep": CommandSpec(
        name="sleep",
        summary="Pause la chaîne de commandes.",
        category="flow",
        example="sleep(ms=150)",
        params=(_p("ms", "int", "Durée en millisecondes.", 100, minimum=0, maximum=5000),),
    ),
    "mode": CommandSpec(
        name="mode",
        summary="Active un mode du profil courant.",
        category="control",
        example='mode(name="grid")',
        params=(_p("name", "str", "Nom du mode.", required=True),),
    ),
    "mode_pick": CommandSpec(
        name="mode_pick",
        summary="Arme la sélection de mode : la prochaine flèche du pad active le mode associé.",
        category="control",
        example='mode_pick(up="grid", down="normal")',
        params=(
            _p("up", "str", "Mode activé par la flèche haut (vide = annule).", ""),
            _p("down", "str", "Mode activé par la flèche bas (vide = annule).", ""),
            _p("left", "str", "Mode activé par la flèche gauche (vide = annule).", ""),
            _p("right", "str", "Mode activé par la flèche droite (vide = annule).", ""),
            _p("timeout", "int", "Délai d'attente du choix en ms (0 = illimité).", 2000, minimum=0, maximum=10000),
        ),
    ),
    "grid": CommandSpec(
        name="grid",
        summary="Arme la grille 3x3 : la prochaine inclinaison du stick place le curseur au centre d'une case.",
        category="control",
        example="grid()",
        params=(
            _p("stick", "str", "Stick qui choisit la case.", "left", choices=("left", "right")),
            _p("threshold", "float", "Inclinaison qui valide une case (0-1).", 0.5, minimum=0.05, maximum=1.0),
            _p("timeout", "int", "Délai avant annulation automatique en ms (0 = illimité).", 2000, minimum=0, maximum=10000),
        ),
    ),
    "joy": CommandSpec(
        name="joy",
        summary="Active, désactive ou bascule le contrôle Joy.",
        category="control",
        example='joy(value="toggle")',
        params=(_p("value", "str", "Action à appliquer.", "toggle", choices=("toggle", "on", "off")),),
    ),
    "window": CommandSpec(
        name="window",
        summary="Affiche ou masque la fenêtre de contrôle Joyflow.",
        category="control",
        example='window(value="toggle")',
        params=(_p("value", "str", "Action à appliquer.", "toggle", choices=("toggle", "on", "off")),),
    ),
    "profile": CommandSpec(
        name="profile",
        summary="Charge un autre profil depuis data/.",
        category="control",
        example='profile(name="afirst")',
        params=(_p("name", "str", "Nom du dossier de profil.", required=True),),
    ),
    "open": CommandSpec(
        name="open",
        summary="Ouvre une application, un fichier ou une URL avec Windows.",
        category="system",
        example='open(target="https://example.com")',
        params=(_p("target", "str", "Chemin ou URL.", required=True),),
    ),
    "open_root": CommandSpec(
        name="open_root",
        summary="Affiche la racine du site dans l'onglet courant du navigateur au premier plan.",
        category="system",
        example="open_root()",
    ),
    "open_console": CommandSpec(
        name="open_console",
        summary="Ouvre une console dans le dossier affiché par l'Explorateur de fichiers.",
        category="system",
        example='open_console(shell="cmd")',
        params=(
            _p(
                "shell",
                "str",
                "Console à lancer : cmd (hébergée par le terminal par défaut de Windows) ou powershell.",
                "cmd",
                choices=("cmd", "powershell"),
            ),
        ),
    ),
    "volume": CommandSpec(
        name="volume",
        summary="Règle le volume système avec les touches média.",
        category="system",
        example='volume(action="up")',
        params=(
            _p("action", "str", "up, down ou mute.", "up", choices=("up", "down", "mute")),
        ),
    ),
    "media": CommandSpec(
        name="media",
        summary="Contrôle la lecture média.",
        category="system",
        example='media(action="play_pause")',
        params=(
            _p(
                "action",
                "str",
                "play_pause, next, previous ou mute.",
                "play_pause",
                choices=("play_pause", "next", "previous", "mute"),
            ),
        ),
    ),
    "log": CommandSpec(
        name="log",
        summary="Écrit un message dans le journal (débogage des profils).",
        category="system",
        example='log(message="Profil test")',
        params=(_p("message", "str", "Message à journaliser.", required=True),),
    ),
    "refresh": CommandSpec(
        name="refresh",
        summary="Recharge le profil actif et réapplique les réglages (profils, actions, macros).",
        category="system",
        example="refresh()",
    ),
    "restart": CommandSpec(
        name="restart",
        summary="Redémarre Joyflow : ferme l'application puis la relance automatiquement.",
        category="system",
        example="restart()",
    ),
    "quit": CommandSpec(
        name="quit",
        summary="Ferme Joyflow proprement (relâche les boutons, arrête le serveur).",
        category="system",
        example="quit()",
    ),
    "macro": CommandSpec(
        name="macro",
        summary="Lance une macro stockée ou ouvre le sélecteur plein écran.",
        category="macros",
        example="macro()",
        params=(
            _p(
                "name",
                "str",
                "Nom de la macro (macros.toml) à lancer directement. "
                "Sans paramètre : ouvre le sélecteur de macros.",
                None,
            ),
        ),
    ),
}

ANALOG_COMMANDS: frozenset[str] = frozenset(name for name, spec in COMMANDS.items() if spec.analog)

_CALL_RE = re.compile(r"^(?P<name>[a-z][a-z0-9_]*)\s*(?:\((?P<args>.*)\))?$", re.DOTALL)
_TOKEN_RE = re.compile(r"^(?P<key>[a-z][a-z0-9_]*)\s*=\s*(?P<value>.+)$", re.DOTALL)
_INT_RE = re.compile(r"^-?\d+$")
_FLOAT_RE = re.compile(r"^-?(?:\d+\.\d*|\d*\.\d+)(?:[eE][+-]?\d+)?$")


def _split_arguments(text: str) -> list[str]:
    if not text.strip():
        return []
    parts: list[str] = []
    buffer: list[str] = []
    quote: str | None = None
    escaped = False
    for char in text:
        if escaped:
            buffer.append(char)
            escaped = False
            continue
        if char == "\\" and quote is not None:
            buffer.append(char)
            escaped = True
            continue
        if quote is not None:
            buffer.append(char)
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            buffer.append(char)
            continue
        if char == ",":
            parts.append("".join(buffer).strip())
            buffer = []
            continue
        buffer.append(char)
    if quote is not None:
        raise CommandError("unterminated quoted string")
    parts.append("".join(buffer).strip())
    if any(not part for part in parts):
        raise CommandError("empty argument (check commas)")
    return parts


def _parse_value(raw: str) -> Any:
    text = raw.strip()
    if not text:
        raise CommandError("missing value")
    if text[0] in {'"', "'"}:
        if len(text) < 2 or text[-1] != text[0]:
            raise CommandError("unterminated quoted string")
        body = text[1:-1]
        result: list[str] = []
        index = 0
        while index < len(body):
            char = body[index]
            if char == "\\" and index + 1 < len(body):
                nxt = body[index + 1]
                mapping = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
                result.append(mapping.get(nxt, nxt))
                index += 2
                continue
            result.append(char)
            index += 1
        return "".join(result)
    lowered = text.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if _INT_RE.match(text):
        return int(text)
    if _FLOAT_RE.match(text):
        return float(text)
    raise CommandError(f"invalid value '{text}' (strings must be quoted)")


def parse_command(raw: str) -> CommandCall:
    """Parse and validate one command string."""
    text = raw.strip()
    match = _CALL_RE.match(text)
    if not match:
        raise CommandError("expected 'name' or 'name(param=value, ...)'")

    name = match.group("name")
    spec = COMMANDS.get(name)
    if spec is None:
        raise CommandError(f"unknown command '{name}'")

    args_text = match.group("args")
    provided: dict[str, Any] = {}
    if args_text is not None:
        for token in _split_arguments(args_text):
            token_match = _TOKEN_RE.match(token)
            if not token_match:
                raise CommandError(f"invalid argument '{token}' (expected key=value)")
            key = token_match.group("key")
            param_spec = next((param for param in spec.params if param.name == key), None)
            if param_spec is None:
                allowed = ", ".join(param.name for param in spec.params) or "none"
                raise CommandError(f"unknown parameter '{key}' for '{name}' (allowed: {allowed})")
            if key in provided:
                raise CommandError(f"duplicate parameter '{key}'")
            provided[key] = _parse_value(token_match.group("value"))

    params: dict[str, Any] = {}
    for param_spec in spec.params:
        if param_spec.name in provided:
            params[param_spec.name] = param_spec.coerce(provided[param_spec.name])
        elif param_spec.required:
            raise CommandError(f"missing required parameter '{param_spec.name}'")
        else:
            params[param_spec.name] = param_spec.default

    return CommandCall(name=name, params=params, raw=text)


def parse_commands(raw_commands: list[str]) -> tuple[list[CommandCall], list[str]]:
    """Parse several command strings, returning parsed calls and errors."""
    calls: list[CommandCall] = []
    errors: list[str] = []
    for raw in raw_commands:
        if not isinstance(raw, str):
            errors.append(f"commande invalide (chaîne attendue) : {raw!r}")
            continue
        try:
            calls.append(parse_command(raw))
        except CommandError as exc:
            errors.append(f"'{raw}' : {exc}")
    return calls, errors


def command_catalog() -> list[dict[str, Any]]:
    """Serialisable description of every command (used by the docs/tests)."""
    catalog: list[dict[str, Any]] = []
    for spec in COMMANDS.values():
        catalog.append(
            {
                "name": spec.name,
                "summary": spec.summary,
                "category": spec.category,
                "example": spec.example,
                "analog": spec.analog,
                "params": [
                    {
                        "name": param.name,
                        "type": param.type,
                        "default": param.default,
                        "required": param.required,
                        "minimum": param.minimum,
                        "maximum": param.maximum,
                        "choices": list(param.choices),
                        "description": param.description,
                    }
                    for param in spec.params
                ],
            }
        )
    return catalog
