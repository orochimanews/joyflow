# Fonctionnalités

Noms précis utilisés dans le code (backend + fenêtre) et points d'entrée.

| Fonctionnalité | Nom code | Backend | Interface |
|---|---|---|---|
| Activation Joy | `joy_enabled`, `set_joy`, `toggle_joy` | `ControllerService` | commutateur de la fenêtre |
| Modes | `Engine.mode`, `profile.modes` | `domain/engine.py` | label de la fenêtre, carré de mode |
| Modes oneshot | `ModeDef.behavior`, `[mode_options.*]` | `domain/profile.py`, `domain/engine.py` | — |
| Mode grille 3x3 | `ModeDef.grid`, `grid()`, `on_grid_pick`, `move_absolute` | `domain/engine.py`, `services/executor.py` | — |
| Profils | `ProfileStore`, `ProfileDef` | `services/profile_store.py` | `data/<profil>/*.toml` |
| Actions | `ActionDef` | `domain/profile.py` | `actions/*.toml` |
| Commandes | `COMMANDS`, `CommandCall` | `domain/commands.py` | `commands.md` |
| Console dans l'Explorateur | `open_console`, `_explorer_folder` | `domain/commands.py`, `inputs/desktop.py`, `services/executor.py` | — |
| Racine du site affiché | `open_root`, `root_url`, `looks_like_url`, `_foreground_url`, `_copied_foreground_url` | `domain/commands.py`, `inputs/desktop.py`, `services/executor.py` | — |
| Sélection de mode one-shot | `mode_pick`, `arm_mode_picker` | `domain/commands.py`, `domain/engine.py`, `services/executor.py` | — |
| Curseur analogique | `move`, `_apply_move` | `services/executor.py` | — |
| Saut du curseur | `jump`, `move_absolute` | `domain/commands.py`, `services/executor.py`, `inputs/desktop.py` | — |
| Molette analogique | `scroll`, `_apply_scroll` | idem | — |
| Flèches sur stick | `stick_arrows`, `_apply_stick_arrows` | `services/executor.py` | — |
| Drag & drop | `drag`, `drag_active` | `_toggle_drag`, `release_all` | — |
| Mapping manette | `GamepadMapping`, `PyGameGamepad` | `inputs/gamepad.py` | `gamepad.toml` |
| Gâchettes seuil | `trigger_threshold` | `Engine.update` | — |
| Hotkey global | `GlobalHotkeyManager` | `services/hotkeys.py` | `[hotkeys]` de `settings.toml` |
| Paramètres | `Settings`, `SettingsStore` | `data/settings.toml` relu à `refresh()` / redémarrage |
| Thème fenêtre | `ctk.set_appearance_mode` | `settings.ui.theme` | `ui/window.py` |
| Taille police fenêtre | `CTkFont` | `settings.ui.font_size` | `ui/window.py` |
| Vitesse curseur | `CursorSettings.speed` | `settings.cursor.speed` × `move()` | `data/settings.toml` |
| Ratio X/Y curseur | `CursorSettings.x_ratio` | `settings.cursor.x_ratio` × `target_x` de `move()` | `data/settings.toml` |
| Journal | `EventJournal` | `services/journal.py` | mémoire (+ trace `JOYFLOW_JOURNAL_FILE`) |
| Stats actions | `record_action` | `services/journal.py` | mémoire (session courante) |
| Instance unique | `SingleInstanceLock` | `data/joyflow.lock` | — |
| Fenêtre de contrôle | `JoyflowWindow`, `run_window` | `ui/window.py` | fenêtre principale |
| Carré de mode | `ModeOverlay`, `OverlaySettings` | `ui/overlay.py` | `[overlay]` de `settings.toml` |
| Macros stockées | `MacroDef`, `macros.toml` | `domain/profile.py`, `services/profile_store.py` | `macros.toml` |
| Sélecteur de macros | `MacroPicker`, `macro()` | `services/overlay.py`, `ui/macro_overlay.py` | `[macro_picker]` de `settings.toml` (placement `position`/`x`/`y`, `center_cursor`, géométrie) |
| Clavier virtuel | `keyboard()`, `KeyboardOverlay` | `services/keyboard.py`, `ui/keyboard_overlay.py`, `services/keyboard_keys.py`, `services/executor.py` | touches utilitaires `hotkey`/`commands`/`text` dans `data/keyboard.toml`, placement `[keyboard]` de `settings.toml` (`position`, `x`, `y`, `center_cursor`) |
| Panneau de mots | `words()`, `WordsOverlay` | `services/words.py`, `ui/words_overlay.py`, `services/words_store.py`, `services/executor.py` | mots/phrases éditables dans `data/words.toml` (`text`, `new_row`), icône ⧉ de copie par bloc (suppression = champ vidé), placement `[words]` de `settings.toml` (`enabled`, `position`, `x`, `y`, `center_cursor`, géométrie) |
| Écriture cyclique | `write()`, `_write_cycle`, `_WriteCycle` | `domain/commands.py`, `services/executor.py` | mode `write` du profil (`actions/write.toml`) |
| Fenêtre afficher/masquer | `window()`, `WindowControl` | `services/window_control.py`, `services/controller_service.py`, `ui/window.py`, `services/executor.py` | — |
| Cycle de vie app | `refresh()`, `restart()`, `quit()`, `AppExitManager` | `services/app_exit.py`, `__main__._exit_from_command` | — |
| Position souris | `mouse_position` | `inputs/desktop.py`, `services/controller_service.py` | case à cocher « Position souris » de la fenêtre |

## Détails d'implémentation

### Carré de mode

Petite fenêtre Tk carrée (20 px par défaut), sans bordures (`overrideredirect`, `-topmost`) sur son
propre thread daemon (`joyflow-overlay`), démarrée par `__main__` y compris en
`--headless` (`--no-overlay` pour la masquer). Fond en dégradé vertical `background` (haut, vert Xbox `#1dbf3b`) → `background_to` (bas, `#0a5a14`) via `blend_colors()`. Elle affiche la lettre du mode
actif (`overlay.labels[mode]`, sinon première lettre), positionnée
`margin_x`/`margin_y` px du coin bas-droit de l'écran primaire (DPI-aware par
thread). Un poll toutes les 300 ms lit `controller.status()` : mode, taille,
marges, opacité (réduite à 40 % si Joy est désactivé) et couleurs sont
réappliquées sans redémarrage (édition du TOML + `refresh()`). Les styles
shell partagés (`WS_EX_NOACTIVATE`/`WS_EX_TOOLWINDOW`) vivent dans
`ui/winstyles.py` : ils sont réappliqués à chaque tick (Tk peut recréer
silencieusement la fenêtre wrapper en cours de route et les perdre) et
empêchent le carré de voler le focus et d'entrer dans la barre des tâches,
Alt-Tab et Win+Tab. La fenêtre de contrôle s'en déclare propriétaire
(`ModeOverlay.attach_owner()`, `GWL_HWNDPARENT`) : le carré reste ainsi « un
seul programme » Joyflow dans Win+Tab. Windows masquant les fenêtres possédées
quand leur propriétaire est minimisée, le carré se détache d'elle pendant ce
temps (`is_minimized()` + détachement, remappé par `_ensure_visible()`) : le HUD
reste affiché même fenêtre réduite, et le propriétaire est rattaché à la
restauration. En `--headless`, il reste non possédé mais invisible du shell.
**`WS_EX_TRANSPARENT` (clics traversants) est volontairement écarté** : sous
Windows il rend la fenêtre Tk entièrement invisible — le petit carré intercepte
donc les clics dans sa zone. Échec de Tk/d'affichage : simple avertissement en
journal, l'application tourne normalement. Ne pas confondre avec
`services/overlay.py` (sélecteur de macros).

### Activation Joy

`Engine.enabled` est la source de vérité. `ControllerService.set_joy()` change
l'état, journalise, et appelle `RoutineExecutor.release_all()` à la
désactivation. Le commutateur de la fenêtre de contrôle appelle
`set_joy()`. Le raccourci global et la commande `joy` passent par le même
service. Le combo `[hotkeys] toggle_joy` de `data/settings.toml` est relu à
chaque `refresh()` : changer le raccourci à chaud s'applique sans redémarrage.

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
valides puis
`MacroPicker.open` affiche le panneau Tk de `ui/macro_overlay.py`
(`MacroOverlayPanel`) : petite fenêtre sans bordure, toujours au premier
plan, légèrement transparente (`-alpha` 0.88), dessinée sur un canvas (lignes
de 10 blocs maximum par défaut, retour à la
ligne forcé avant un bloc par `new_row = true` sur la macro). Le placement à
l'écran est personnalisable dans `[macro_picker]` de `data/settings.toml`
(`position` : center/bottom/top/left/right, ou coordonnées personnalisées
`x`/`y` en pixels depuis le bord gauche/haut — clés absentes, le préréglage
s'applique pour ces axes ; `center_cursor` : centrer le curseur au milieu du
panneau à l'ouverture) avec la géométrie (`block_width`, `block_height`,
`gap`, `columns`, `font_size`) ; les valeurs
sont lues à chaque ouverture du
panneau (`MacroPicker(settings_provider=...)`), donc une édition du TOML
(+ `refresh()`) s'applique au prochain `macro()`. Le centrage du curseur est
fait par le panneau lui-même (`center_cursor` appelé avec le centre du
panneau, plus le centre de l'écran) et sauté en `--headless` (aucun panneau).
Possible
uniquement quand le runtime est prêt (`window.py` appelle
`picker.mark_loop_running()` quand la boucle Tk démarre, donc
`--headless` journalise un avertissement et continue). Un clic sur un bloc
appelle `MacroPicker.select` (en processus, depuis le thread Tk) → la session
est fermée, le panneau détruit, puis la macro est soumise à l'exécuteur comme
action `macro:<nom>` (stats incluses) ; le coin ✕, Échap ou la perte de focus
(clic ailleurs) appellent `MacroPicker.cancel`.
`macro(name="x")` court-circuite le sélecteur et soumet directement la macro
(`ControllerService.run_macro`). Ne pas confondre avec `ui/overlay.py`
(carré de mode Tk) — même discipline de threads (Tcl libéré sur son thread).

### Écriture cyclique (`write`)

`write(value="a b c d", sep=" ")` (catégorie clavier) tape un élément d'une
liste et le **sélectionne** : rappuyer sur la même action efface l'élément tapé
(autant d'appels `hotkey("backspace")` que de caractères) puis tape le
suivant, avec retour au premier après le dernier. Toute **autre action
exécutée** (`_run_chain`, comparaison `action.name`) **valide** la sélection :
le texte tapé reste, le cycle repart du premier élément. L'état
`RoutineExecutor._write_armed` (`_WriteCycle` : action, items, index, texte
tapé) est déchargé par `reset_analog()` (changement de mode/profil, Joy off,
perte de manette) et `release_all()`. `sep` découpe `value` (espaces
superflus retirés) ; une liste vide interrompt la chaîne avec l'erreur
« write : liste vide ». Le profil `afirst` fournit un mode `write` toggle
(`actions/write.toml`) : Back entre/sort, RB cycle a b c d, LB e f g h,
A i j k l, B m n o p, X q r s t, Y u v w x y z, RT les chiffres, LT les
accents courants (é è ê à ç ù), L3 les accents rares, Start la ponctuation,
pad ← ⌫ / → espace / ↓ entrée.

### Effacement du dernier mot (`erase_word`)

`erase_word(count=1)` (catégorie clavier) efface le dernier mot avant le
curseur en envoyant `Ctrl+Retour arrière` (`hotkey("ctrl+backspace")`) autant
de fois que `count` (1..20). C'est la suppression de mot native de Windows :
la ponctuation et les accents sont traités par l'application active, qui garde
son propre comportement si elle remappe ce raccourci. La commande ne touche pas
au cycle `write()` et peut être enchaînée dans n'importe quelle action.

### Curseur

`radial_deadzone` → `apply_curve` → vitesse cible → `smooth_velocity` →
accumulation fractionnaire → `DesktopInput.move_relative(int, int)`.
Le lissage est indépendant du framerate (`exp(-dt/accel)`). Le résidu évite de
perdre les petits mouvements à basse vitesse.

**Arrêt instantané** : `smooth_velocity` renvoie 0 dès que la cible est 0
(stick relâché) — l'accélération douce ne produit jamais de glisse finale.
Le multiplicateur `settings.cursor.speed` (0.25–4.0, `[cursor]` de
`data/settings.toml`) s'applique à la vitesse `move()` de toutes les actions, via
`RoutineExecutor.set_cursor_speed` (rechargé par `on_settings_changed`).

**Ratio largeur / hauteur** : `settings.cursor.x_ratio` (0.25–4.0, défaut 1.0,
`[cursor]` de `data/settings.toml`) multiplie uniquement la vitesse cible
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
désactivation/déconnexion/erreur appelle `release_all()`.

### Manette en arrière-plan

`PyGameGamepad` force `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1` et
`SDL_JOYSTICK_THREAD=1`. Le thread SDL est celui qui dispatche les messages
`WM_INPUT` des paquets RawInput : sans lui (et avec le driver vidéo `dummy` qui
ne pompe rien), l'état de la manette restait figé dès qu'une autre fenêtre que
le terminal avait le focus. Le backend SDL effectif est journalisé à la
connexion (`backend=XInput/RawInput/HIDAPI`) car il change l'ordre des
axes/boutons bruts. Le bouton Share des manettes Xbox Series est exposé comme
entrée canonique `share` (alias SDL `misc1`), index brut 15 par défaut ;
XInput ne le remonte pas, seul RawInput/HIDAPI le fait.

### Profils

Le dossier = identité. `profile.toml` décrit modes/description ;
`actions/*.toml` les liaisons (`main.toml` est un fichier comme les autres) ;
`gamepad.toml` le mapping. L'application ne les écrit
jamais. Création = copie d'un profil existant, activation = rechargement +
persistance de `settings.app.profile`.

### Fenêtre de contrôle

Fenêtre CustomTkinter (`ui/window.py`) sur le thread principal : commutateur
« Contrôle Joy » (appelle `set_joy`), mode courant, état manette (nom coloré
vert/rouge), première erreur/avertissement du profil et bouton Quitter. Un
`after()` toutes les 500 ms relit `controller.status()` (léger : un verrou +
un dict) et rafraîchit les libellés, le commutateur étant protégé contre la
boucle de signal. Thème (`[ui] theme`) et taille de police (`[ui] font_size`)
viennent de `data/settings.toml`. Quand la boucle Tk démarre, la fenêtre
appelle `mark_loop_running()` sur le sélecteur de macros et le clavier
virtuel, qui autorisent alors leurs panneaux.
