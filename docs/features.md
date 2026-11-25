# Fonctionnalités

Noms précis utilisés dans le code (backend/frontend) et points d'entrée.

| Fonctionnalité | Nom code | Backend | Frontend |
|---|---|---|---|
| Activation Joy | `joy_enabled`, `set_joy`, `toggle_joy` | `ControllerService`, `/api/joy` | pill header, hero dashboard |
| Modes | `Engine.mode`, `profile.modes` | `domain/engine.py`, `/api/mode` | chips dashboard |
| Modes oneshot | `ModeDef.behavior`, `[mode_options.*]` | `domain/profile.py`, `domain/engine.py` | badge oneshot page Actions |
| Mode grille 3x3 | `ModeDef.grid`, `grid()`, `on_grid_pick`, `move_absolute` | `domain/engine.py`, `services/executor.py` | — |
| Profils | `ProfileStore`, `ProfileDef` | `services/profile_store.py`, `/api/profiles` | `pages/profiles.js` |
| Actions | `ActionDef` | `domain/profile.py`, `/api/actions` | `pages/actions.js` |
| Commandes | `COMMANDS`, `CommandCall` | `domain/commands.py`, `/api/commands` | `pages/commands.js` |
| Console dans l'Explorateur | `open_console`, `_explorer_folder` | `domain/commands.py`, `inputs/desktop.py`, `services/executor.py` | catalogue commandes |
| Racine du site affiché | `open_root`, `root_url`, `_foreground_url` | `domain/commands.py`, `inputs/desktop.py`, `services/executor.py` | catalogue commandes |
| Sélection de mode one-shot | `mode_pick`, `arm_mode_picker` | `domain/commands.py`, `domain/engine.py`, `services/executor.py` | catalogue commandes |
| Curseur analogique | `move`, `_apply_move` | `services/executor.py` | commandes |
| Molette analogique | `scroll`, `_apply_scroll` | idem | commandes |
| Flèches sur stick | `stick_arrows`, `_apply_stick_arrows` | `services/executor.py` | commandes |
| Drag & drop | `drag`, `drag_active` | `_toggle_drag`, `release_all` | badge dashboard |
| Mapping manette | `GamepadMapping`, `PyGameGamepad` | `inputs/gamepad.py`, `/api/gamepad` | `pages/gamepad.js` |
| Gâchettes seuil | `trigger_threshold` | `Engine.update` | page Manette |
| Hotkey global | `GlobalHotkeyManager` | `services/hotkeys.py` | champ paramètres |
| Paramètres | `Settings`, `SettingsStore` | `/api/settings` | `pages/settings.js` |
| Thème | `data-theme`, `applyAppearance` | `settings.ui.theme` | `styles/base.css`, header |
| Taille police | `--font-base` | `settings.ui.font_size` | `applyAppearance`, stepper |
| Vitesse curseur | `CursorSettings.speed` | `settings.cursor.speed` × `move()` | `pages/settings.js`, slider |
| Ratio X/Y curseur | `CursorSettings.x_ratio` | `settings.cursor.x_ratio` × `target_x` de `move()` | `pages/settings.js`, slider |
| Journal | `EventLog` | `services/database.py`, `/api/logs` | `pages/logs.js` |
| Stats actions | `ActionStat` | `/api/stats` | dashboard |
| Toasts | `showToast` | — | `ui/toast.js` |
| Modales | `openModal`, `confirmDialog` | — | `ui/modal.js` |
| Raccourcis onglets | `setupShortcuts` | — | `main.js` |
| Menu mobile | `setMenuOpen`, `.main-nav.open` | — | `main.js`, CSS |
| Fenêtre secours | `show_fallback_window` | — | CustomTkinter |
| Carré de mode | `ModeOverlay`, `OverlaySettings` | `ui/overlay.py`, `/api/settings` | `pages/settings.js` |
| Macros stockées | `MacroDef`, `macros.toml` | `domain/profile.py`, `services/profile_store.py`, `/api/macros` | page Commandes |
| Sélecteur de macros | `MacroPicker`, `macro()` | `services/overlay.py`, `ui/macro_overlay.py`, `routes/overlay.py` | — |
| Clavier virtuel | `keyboard()`, `KeyboardOverlay` | `services/keyboard.py`, `ui/keyboard_overlay.py`, `services/keyboard_keys.py`, `services/executor.py` | catalogue commandes |
| Cycle de vie app | `refresh()`, `restart()`, `quit()`, `AppExitManager` | `services/app_exit.py`, `routes/app.py`, `__main__._exit_from_command` | catalogue commandes |

## Détails d'implémentation

### Carré de mode

Petite fenêtre Tk carrée (20 px par défaut), sans bordures (`overrideredirect`, `-topmost`) sur son
propre thread daemon (`joyflow-overlay`), démarrée par `__main__` y compris en
`--headless` (`--no-overlay` pour la masquer). Fond en dégradé vertical `background` (haut, vert Xbox `#1dbf3b`) → `background_to` (bas, `#0a5a14`) via `blend_colors()`. Elle affiche la lettre du mode
actif (`overlay.labels[mode]`, sinon première lettre), positionnée
`margin_x`/`margin_y` px du coin bas-droit de l'écran primaire (DPI-aware par
thread). Un poll toutes les 300 ms lit `controller.status()` : mode, taille,
marges, opacité (réduite à 40 % si Joy est désactivé) et couleurs sont
réappliqués sans redémarrage ; `PUT /api/settings` pousse
`overlay.apply_settings()` immédiatement. `WS_EX_NOACTIVATE`/`WS_EX_TOOLWINDOW`
évitent de voler le focus et l'entrée dans la barre des tâches.
**`WS_EX_TRANSPARENT` (clics traversants) est volontairement écarté** : sous
Windows il rend la fenêtre Tk entièrement invisible — le petit carré intercepte
donc les clics dans sa zone. Échec de Tk/d'affichage : simple avertissement en
journal, l'application tourne normalement. Ne pas confondre avec
`services/overlay.py` (sélecteur de macros pywebview).

### Activation Joy

`Engine.enabled` est la source de vérité. `ControllerService.set_joy()` change
l'état, journalise, et appelle `RoutineExecutor.release_all()` à la
désactivation. Le header et le dashboard appellent `/api/joy` puis rafraîchissent
`/api/status`. Le raccourci global et la commande `joy` passent par le même
service.

### Modes

Index précalculé `Engine._index` (actions du mode + actions globales `*`).
Les actions sont lues dans chaque fichier `actions/*.toml`
(triés par nom, `main.toml` comme les autres) ; un fichier peut déclarer un
mode absent de `profile.toml` : il
est ajouté automatiquement avec un avertissement. `mode = "all"` (ou `"global"`)
est un alias de `"*"` : l'action est active dans tous les modes. `button` est
facultatif : vide ou absent, `ActionDef.source = ""` et l'action reste dans
`profile.actions` (page Actions, étiquette « Non liée »), mais
`actions_for_mode()` l'écarte de l'index du moteur : aucune entrée de manette
ne peut la déclencher.

### Modes oneshot et grille

`profile.toml` déclare `[mode_options.<mode>]` (modèle `ModeDef`, parsing
`parse_mode_options`). `behavior = "oneshot"` : le moteur retient le mode
précédent (`_return_mode`) et le réactive à la prochaine arête « press » ; la
sortie saute l'analogique du tick (`switched`). `grid = true` : à l'entrée,
`RoutineExecutor.on_mode_entered` centre le curseur (`move_absolute` sur le
centre de l'écran) ; le stick configuré (`stick`, seuil `threshold`) est
surveillé dans `Engine._process_grid` — arme quand le stick revient près du
centre, puis `on_grid_pick(col, row)` place le curseur au centre de la case
(écran/6) et referme le mode. La grille est « curseur seul » : `on_grid_pick`
n'appelle que `move_absolute`, aucun clic n'est émis et le profil fourni ne
déclare aucune action `click()` en `mode = "grid"`. `stick = "left" | "right"`
choisit le stick de sélection (défaut `left`). La direction est lue par
composante (seuil/2 par axe) : flick axial ou diagonal, les 8 cases extérieures
sont accessibles — une diagonale vise un coin. Écran primaire uniquement
(`GetSystemMetrics`). Voir commands.md pour la syntaxe TOML.

### Grille 3x3 en commande (`grid()`)

Variante **sans mode** : `grid(stick="left", threshold=0.5, timeout=2000)`
(exécuteur → `ControllerService.arm_grid_pick` → `Engine.arm_grid_pick`)
arme le même pick one-shot sans quitter le mode courant — plus de liaison
double sur le bouton d'entrée, plus de risque de casse au renommage d'un
mode. Au déclenchement, `ControllerService._center_cursor` centre le curseur,
puis `Engine._pick_grid_cell` surveille le stick (même garde de recentrage et
mêmes secteurs que le mode grille, helper `_grid_cell`) et appelle
`on_grid_pick(col, row)`. Tout appui frais annule (et est consommé), le
timeout aussi ; désactivation de Joy, changement de profil ou de mode
désarment (`_disarm_grid_command`). Le profil `afirst` utilise cette
commande sur LB ; le mode grille reste disponible pour les profils qui le
déclarent.

### Sélection de mode one-shot (`mode_pick`)

`mode_pick(up=…, down=…, left=…, right=…, timeout=…)` arme un état one-shot
dans le moteur : `RoutineExecutor._execute` appelle
`ControllerService.arm_mode_picker` (validation des modes contre
`engine.modes`, journalisation) qui arme `Engine` (`_pick_armed`/
`_pick_mapping`/`_pick_deadline`). Tant que le sélecteur est armé, `update()`
consomme la prochaine arête « press » : une flèche du pad mappée bascule vers
le mode (`_process_mode_picker`, ordre fixe haut → bas → gauche → droite), tout
autre appui annule — l'appui est toujours avalé (aucune action du mode courant
ni du mode cible ne se déclenche). `timeout` (ms, 0 = illimité) désarme sans
effet ; Joy off, un changement de profil, `reset_inputs` ou un `mode()`
explicite désarment aussi.

### Macros (sélecteur canvas compact)

Les blocs `[[macro]]` (`name` unique, `label`, `commands`, `enabled`) vivent
dans `data/<profil>/macros.toml` **ou dans n'importe quel fichier
`actions/*.toml`** (`ProfileStore._parse_macro_blocks`, erreurs préfixées par
le fichier) : en cas de doublon, `macros.toml` gagne puis les fichiers
d'actions par ordre alphabétique, erreurs collectées comme pour les actions,
pas de commandes analogiques.
`macro()` (exécuteur) → `ControllerService.show_macro_picker()` : bascule
ouvrir/fermer — si le sélecteur est déjà ouvert, un second appui sur la touche
appelle `MacroPicker.cancel` au lieu de rouvrir. Sinon filtre les macros
valides, centre le curseur (`_center_cursor`, écran primaire) puis
`MacroPicker.open` affiche le panneau Tk de `ui/macro_overlay.py`
(`MacroOverlayPanel`) : petite fenêtre sans bordure, toujours au premier
plan, **centrée** sur l'écran et légèrement transparente (`-alpha` 0.88),
dessinée sur un canvas (lignes de 10 blocs maximum, retour à la ligne forcé
avant un bloc par `new_row = true` sur la macro). Possible
uniquement quand le runtime est prêt (`window.py` appelle
`picker.mark_loop_running()` via le callback de `webview.start`, donc
`--headless` journalise un avertissement et continue). Un clic sur un bloc
appelle `MacroPicker.select` (en processus, depuis le thread Tk) → la session
est fermée, le panneau détruit, puis la macro est soumise à l'exécuteur comme
action `macro:<nom>` (stats incluses) ; le coin ✕, Échap ou la perte de focus
(clic ailleurs) appellent `MacroPicker.cancel`. Les routes
`GET /api/overlay` / `POST /api/overlay/select` / `cancel` restent disponibles
pour l'introspection et le pilotage à distance de la session.
`macro(name="x")` court-circuite le sélecteur et soumet directement la macro
(`ControllerService.run_macro`). Ne pas confondre avec `ui/overlay.py`
(carré de mode Tk) — même discipline de threads (Tcl libéré sur son thread).

### Curseur

`radial_deadzone` → `apply_curve` → vitesse cible → `smooth_velocity` →
accumulation fractionnaire → `DesktopInput.move_relative(int, int)`.
Le lissage est indépendant du framerate (`exp(-dt/accel)`). Le résidu évite de
perdre les petits mouvements à basse vitesse.

**Arrêt instantané** : `smooth_velocity` renvoie 0 dès que la cible est 0
(stick relâché) — l'accélération douce ne produit jamais de glisse finale.
Le multiplicateur `settings.cursor.speed` (0.25–4.0, réglage UI « Vitesse du
curseur ») s'applique à la vitesse `move()` de toutes les actions, via
`RoutineExecutor.set_cursor_speed` (rechargé par `on_settings_changed`).

**Ratio largeur / hauteur** : `settings.cursor.x_ratio` (0.25–4.0, défaut 1.0,
réglage UI « Ratio largeur / hauteur ») multiplie uniquement la vitesse cible
horizontale (`target_x`) avant le lissage. À 1.5, le curseur parcourt 1,5× plus
de distance en largeur qu'en hauteur — utile sur un écran 16/9. La composante
verticale reste inchangée (le paramètre `vertical_scale` de `move()` continue
de s'y appliquer) ; la molette, la grille 3x3 et les déplacements absolus ne
sont pas concernés. Appliqué via `RoutineExecutor.set_cursor_x_ratio`, rechargé
par `on_settings_changed`. Comme il agit sur la vitesse cible et non sur le pas
final, l'arrêt instantané au relâchement du stick est conservé et les résidus
fractionnaires restent cohérents par axe.

### Drag

`RoutineExecutor` garde `_drag_active` et `_pressed_buttons`. Toute
désactivation/déconnexion/erreur appelle `release_all()`. Le dashboard affiche
`status.drag_active`.

### Manette en arrière-plan

`PyGameGamepad` force `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1` et
`SDL_JOYSTICK_THREAD=1`. Le thread SDL est celui qui dispatche les messages
`WM_INPUT` des paquets RawInput : sans lui (et avec le driver vidéo `dummy` qui
ne pompe rien), l'état de la manette restait figé dès qu'une autre fenêtre que
le terminal avait le focus. Le backend SDL effectif est journalisé à la
connexion (`backend=XInput/RawInput/HIDAPI`) car il change l'ordre des
axes/boutons bruts.

### Profils

Le dossier = identité. `profile.toml` décrit modes/description ;
`actions/*.toml` les liaisons (`main.toml` est un fichier comme les autres) ;
`gamepad.toml` le mapping. L'UI ne les écrit
jamais. Création = copie d'un profil existant, activation = rechargement +
persistance de `settings.app.profile`.

### UI

SPA à routage hash (`#/accueil`, ...), modules `mount()`, polling statut global
(1,5 s), polling manette 250 ms uniquement sur sa page, polling journal 6 s.
`applyAppearance` propage thème et police. Les modales gèrent Échap, clic
extérieur et piège de focus.
