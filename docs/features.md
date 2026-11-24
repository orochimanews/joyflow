# Fonctionnalités

Noms précis utilisés dans le code (backend/frontend) et points d'entrée.

| Fonctionnalité | Nom code | Backend | Frontend |
|---|---|---|---|
| Activation Joy | `joy_enabled`, `set_joy`, `toggle_joy` | `ControllerService`, `/api/joy` | pill header, hero dashboard |
| Modes | `Engine.mode`, `profile.modes` | `domain/engine.py`, `/api/mode` | chips dashboard |
| Profils | `ProfileStore`, `ProfileDef` | `services/profile_store.py`, `/api/profiles` | `pages/profiles.js` |
| Actions | `ActionDef` | `domain/profile.py`, `/api/actions` | `pages/actions.js` |
| Commandes | `COMMANDS`, `CommandCall` | `domain/commands.py`, `/api/commands` | `pages/commands.js` |
| Curseur analogique | `move`, `_apply_move` | `services/executor.py` | commandes |
| Molette analogique | `scroll`, `_apply_scroll` | idem | commandes |
| Drag & drop | `drag`, `drag_active` | `_toggle_drag`, `release_all` | badge dashboard |
| Mapping manette | `GamepadMapping`, `PyGameGamepad` | `inputs/gamepad.py`, `/api/gamepad` | `pages/gamepad.js` |
| Gâchettes seuil | `trigger_threshold` | `Engine.update` | page Manette |
| Hotkey global | `GlobalHotkeyManager` | `services/hotkeys.py` | champ paramètres |
| Paramètres | `Settings`, `SettingsStore` | `/api/settings` | `pages/settings.js` |
| Thème | `data-theme`, `applyAppearance` | `settings.ui.theme` | `styles/base.css`, header |
| Taille police | `--font-base` | `settings.ui.font_size` | `applyAppearance`, stepper |
| Journal | `EventLog` | `services/database.py`, `/api/logs` | `pages/logs.js` |
| Stats actions | `ActionStat` | `/api/stats` | dashboard |
| Toasts | `showToast` | — | `ui/toast.js` |
| Modales | `openModal`, `confirmDialog` | — | `ui/modal.js` |
| Raccourcis onglets | `setupShortcuts` | — | `main.js` |
| Menu mobile | `setMenuOpen`, `.main-nav.open` | — | `main.js`, CSS |
| Fenêtre secours | `show_fallback_window` | — | CustomTkinter |

## Détails d'implémentation

### Activation Joy

`Engine.enabled` est la source de vérité. `ControllerService.set_joy()` change
l'état, journalise, et appelle `RoutineExecutor.release_all()` à la
désactivation. Le header et le dashboard appellent `/api/joy` puis rafraîchissent
`/api/status`. Le raccourci global et la commande `joy` passent par le même
service.

### Modes

Index précalculé `Engine._index` (actions du mode + actions globales `*`).
`actions.toml` peut déclarer un mode absent de `profile.toml` : il est ajouté
automatiquement avec un avertissement.

### Curseur

`radial_deadzone` → `apply_curve` → vitesse cible → `smooth_velocity` →
accumulation fractionnaire → `DesktopInput.move_relative(int, int)`.
Le lissage est indépendant du framerate (`exp(-dt/accel)`). Le résidu évite de
perdre les petits mouvements à basse vitesse.

### Drag

`RoutineExecutor` garde `_drag_active` et `_pressed_buttons`. Toute
désactivation/déconnexion/erreur appelle `release_all()`. Le dashboard affiche
`status.drag_active`.

### Profils

Le dossier = identité. `profile.toml` décrit modes/description ;
`actions.toml` les liaisons ; `gamepad.toml` le mapping. L'UI ne les écrit
jamais. Création = copie d'un profil existant, activation = rechargement +
persistance de `settings.app.profile`.

### UI

SPA à routage hash (`#/accueil`, ...), modules `mount()`, polling statut global
(1,5 s), polling manette 250 ms uniquement sur sa page, polling journal 6 s.
`applyAppearance` propage thème et police. Les modales gèrent Échap, clic
extérieur et piège de focus.
