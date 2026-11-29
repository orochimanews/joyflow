# Tâches

## Terminé

- [x] Carré de mode visible même fenêtre réduite : Windows masque les fenêtres
      possédées quand leur propriétaire est minimisée, le carré disparaissait
      donc avec la fenêtre de contrôle. Pendant la réduction, l'overlay
      détache son propriétaire (`winstyles.is_minimized()` + owner 0 explicite
      dans `apply_overlay_styles`) et se remmappe (`_ensure_visible`) ; il est
      rattaché à la restauration (groupement Win+Tab conservé le reste du
      temps). Validé en réel : deux cycles réduire/restaurer, carré présent
      et propriétaire réattaché à chaque fois.

- [x] Panneau de mots (`words()`) : blocs de mots/phrases de `data/words.toml`
      copiés dans le presse-papiers, boutons Copier/Coller du bandeau
      (collage dans la fenêtre active), édition en écrivant dans l'input de
      chaque bloc (écriture dans `words.toml`, le fichier est relu à chaque
      ouverture), blocs `new_row`, réglages `[words]` de `settings.toml`
      (`enabled`, géométrie, placement). Nouveaux modules
      `services/words.py`, `services/words_store.py`, `ui/words_overlay.py`.

- [x] Overlays hors de Win+Tab : le carré de mode apparaissait parfois comme un
      programme à part dans la vue des tâches (le style `WS_EX_TOOLWINDOW`
      n'était appliqué qu'une fois, et Tk peut recréer la fenêtre wrapper en
      perdant le style). Nouveau module partagé `ui/winstyles.py` : styles
      réappliqués à chaque tick pour le carré, le clavier virtuel et le
      sélecteur de macros (qui n'en avait aucun), et carré rattaché à la
      fenêtre de contrôle (`ModeOverlay.attach_owner`) pour rester « un seul
      programme » Joyflow dans Win+Tab.

## Terminé (v0.3)

- [x] Commande `jump(x=960, y=540)` : saut du curseur à des coordonnées
      absolues de l'écran (coordonnées négatives acceptées pour un écran
      secondaire). Spec dans `domain/commands.py`, exécution via
      `DesktopInput.move_absolute` dans `services/executor.py`,
      documentation dans `commands.md`.

## Terminé (v0.2 — allègement)

- [x] Retrait de l'UI web : frontend Vite/JS supprimé, plus de Pywebview,
      plus d'API HTTP locale (FastAPI/uvicorn retirés des dépendances).
- [x] Fenêtre de contrôle CustomTkinter (`ui/window.py`) : commutateur Joy,
      mode courant, état manette, avertissements profil, bouton Quitter ;
      polling 500 ms. Les réglages restent dans `data/*.toml`.
- [x] Instance unique par verrou fichier (`data/joyflow.lock`,
      `services/single_instance.py`) à la place de la sonde HTTP.
- [x] Overlays conservés tels quels (carré de mode, sélecteur de macros,
      clavier virtuel) ; `dev.bat` / `deploy.bat` simplifiés sans frontend.

## Terminé (v0.1)

- [x] CLI, configuration `.env`, logs rotatifs.
- [x] Lecteur SDL2/pygame avec mapping TOML, hotplug, gâchettes normalisées.
- [x] Moteur : press/release/hold/analog, modes, actions globales, seuils.
- [x] Commandes : click, down/up, drag, move, scroll, scroll_steps, key, text,
      sleep, mode, joy, profile, open, volume, media, log.
- [x] Backend pynput + fallback indisponible + `release_all` sécurisé.
- [x] Profils TOML, copie, activation, suppression protégée, erreurs non
      bloquantes.
- [x] Settings TOML, patch partiel, thème, police, Joy au démarrage, hotkey.
- [x] Vitesse du curseur réglable dans les paramètres (`cursor.speed`,
      multiplicateur 0.25–4.0 appliqué aux actions `move()`) et arrêt
      instantané au relâchement du stick (plus d'effet patinoire).
- [x] Ratio largeur / hauteur du curseur (`cursor.x_ratio`, 0.25–4.0,
      défaut 1.0) : à 1.5 le stick déplace 1,5× plus vite en largeur qu'en
      hauteur, car l'écran est plus large que haut. Appliqué uniquement à
      `target_x` de `move()` (molette, grille et absolu inchangés).
- [x] Journal d'événements et stats d'actions en mémoire (`EventJournal`),
      trace texte optionnelle (`JOYFLOW_JOURNAL_FILE`).
- [x] UI : 7 pages, navigation sticky, menu mobile, thèmes, toasts, modales,
      raccourcis Chrome, responsive, stepper de police.
- [x] Page Manette temps réel (index bruts, axes, hat, mapping).
- [x] Icône, dev.bat, deploy.bat, spec PyInstaller, raccourci.
- [x] `dev.bat` mono-terminal : Vite dans le même terminal, fermeture complète
      (fenêtre → Joyflow → Vite → terminal), sans fenêtre DevTools par défaut
      (`--devtools` pour l'activer).
- [x] Modes oneshot (`[mode_options.<mode>] behavior = "oneshot"`) et mode
      grille 3x3 (`grid = true`, `stick = "left" | "right"`) : curseur centré
      à l'entrée, case choisie au stick puis sortie automatique, **sans clic**
      (curseur seul ; les actions `grid_click_*` du profil fourni sont retirées).
- [x] Carré de mode overlay (20 px, dégradé vert Xbox, sans vol de focus) : taille,
      marges x/y, opacité, couleurs et lettre personnalisée par mode
      (`[overlay]` dans settings.toml, réglages appliqués sans redémarrage),
      visible aussi en `--headless` (`--no-overlay` pour le masquer).
- [x] Documentation utilisateur + agent + docs/.
- [x] 80 tests pytest, build Vite, smoke API.- [x] Validation navigateur des 7 pages (aucune erreur console, pas d'overflow).
- [x] Fenêtre Pywebview réelle (icône .ico corrigée).
- [x] Build exe PyInstaller et raccourci racine.
- [x] Correctif exe : `LookupError: unknown encoding: idna` au restart depuis
      l'exe (probe `/api/health` sur `localhost`). PyInstaller n'embarque pas le
      codec `idna` résolu dynamiquement par `socket.getaddrinfo` : ajout des
      `hiddenimports` `encodings.idna` / `encodings.punycode` dans
      `joyflow.spec`.
- [x] Exe packagé validé : API headless, UI embarquée (`/assets` 200), fenêtre.
- [x] Macros stockées (`macros.toml` **ou tout fichier `actions/*.toml`**,
      blocs `[[macro]]` name/label/commands ; en cas de doublon `macros.toml`
      gagne, erreurs préfixées par le fichier) et
      commande `macro()` : sélecteur plein écran pywebview (curseur centré,
      blocs cliquables, Échap/clic hors blocs pour annuler) ou exécution
      directe `macro(name="...")`. Endpoints `/api/macros`, `/api/overlay`.
- [x] Sélecteur de macros redessiné en canvas : panneau Tk compact
      (`ui/macro_overlay.py`), centré, légèrement transparent (alpha 0.88),
      à la place de la fenêtre pywebview plein écran (page `overlay.html`
      retirée du frontend) ; annulation par ✕, Échap ou clic ailleurs.
- [x] Sélecteur de macros en lignes de 10 blocs maximum ;
      `new_row = true` dans un bloc `[[macro]]` force un retour
      à la ligne avant ce bloc (clé `MacroDef.new_row`).
- [x] Taille des blocs du sélecteur personnalisable : section
      `[macro_picker]` de `data/settings.toml` (`block_width`,
      `block_height`, `gap`, `columns`, `font_size`) + curseurs dans la
      page Réglages avec aperçu ; lus au moment de l'ouverture du panneau
      (`MacroPicker` reçoit un `settings_provider`). Placement à l'écran
      du sélecteur et du clavier dans la même section (`position` :
      center/bottom/top/left/right, `x`/`y` personnalisés en pixels depuis
      les bords gauche/haut, `center_cursor`) et `[keyboard]` dédiée au
      clavier (`ui/panel_position.py`, logique partagée).
- [x] Correctif régression sélecteur : `MacroPicker.open` lance
      désormais lui-même la méthode `start()` de l'overlay (la factory ne
      faisait que construire le panneau — thread jamais démarré, fenêtre
      invisible, session bloquée sur « déjà ouvert »). Diagnostic de
      visibilité journalisé à chaque ouverture
      (`Macro panel shown WxH+X+Y viewable topmost above`).
- [x] Grille 3x3 en commande `grid(stick, threshold, timeout)` : pick one-shot
      sans changer de mode (`Engine.arm_grid_pick`), curseur centré à
      l'armement, annulation par rappui/timeout/désactivation. Corrige la
      sortie instantanée du mode grille (double liaison `lb` : entrée + sortie
      dans le même mode après un renommage).
- [x] Retrait des modes `scroll` et `media` du profil fourni : le défilement
      reste lié au stick droit (`scroll`) et à LB/RB (`scroll_steps`),
      personnalisable dans `actions/main.toml` ; les commandes `media`/`volume`
      restent disponibles pour toute liaison personnalisée.
- [x] `button` facultatif dans `[[action]]` : vide ou absent, l'action est
      conservée (« Non liée » dans l'UI) sans être déclenchée par la manette ;
      `validate_action_trigger` ne valide que le trigger lui-même dans ce cas.
- [x] Fichier d'actions principal : chaque profil lit tous les `actions/*.toml`
      par ordre de nom, `main.toml` est un fichier comme les autres (l'ancien
      `actions.toml` à la racine du profil n'est plus lu) ; profil fourni, UI
      (« Éditer main.toml ») et docs alignés.
- [x] Fermeture rapide de l'application : `_shutdown` arrête serveur, overlay et
      contrôleur en parallèle (le plus lent des joins remplace leur somme,
      ~10 s au pire en série), joins individuels réduits (2–3 s → 1–2 s) et
      `os._exit` après le nettoyage (l'interpréteur traînait plusieurs secondes
      à démonter pynput/pygame/webview). Arrêt mesuré : ~0,3 s.
- [x] Dictée vocale push-to-talk (faster-whisper) : prototype complet testé
      puis **retiré** — la transcription post-énoncé (~1–2 s de latence sur
      CPU) est moins réactive que la dictée intégrée de Windows, qui écrit en
      continu. Voir « Idées hors périmètre » pour la variante streaming.
- [x] Commandes de cycle de vie : `refresh()` (recharge le profil actif et
      réapplique les réglages — `data/settings.toml` est relu à chaque
      `refresh()`, donc une édition manuelle à chaud, p. ex. le raccourci
      `[hotkeys] toggle_joy`, s'applique sans redémarrage ; les commentaires
      du fichier restent perdus à la réécriture), `restart()` (arrêt propre
      puis relance
      automatique d'une nouvelle instance, `--delay-start` interne pour
      laisser le port se libérer) et `quit()` (arrêt propre). Arrêt piloté par
      `AppExitManager` (`services/app_exit.py`) : le gestionnaire enregistré
      par `__main__` tourne sur un thread détaché (jamais depuis le worker de
      l'exécuteur). Endpoints `POST /api/app/refresh|restart|quit` et macros
      du profil fourni (`joy_off`, `refresh`, `restart`, `quitter`).
- [x] Clavier virtuel `keyboard()` : panneau Tk toujours au premier plan
      (`ui/keyboard_overlay.py`) à cliquer avec le curseur, sans vol de focus
      (`WS_EX_NOACTIVATE` réappliqué à chaque tick : Tk recrée la fenêtre
      wrapper au premier mapping et perdait le style ; le sélecteur de macros
      rend aussi le focus à la fenêtre d'avant après un choix). Reste
      ouvert jusqu'à fermeture explicite (✕ agrandie ou rappui — bascule
      toggle), touches ⇧ majuscule one-shot, espace/retour/entrée. Rangée de
      raccourcis entièrement définie par `data/keyboard.toml` (fichier relu à
      chaque ouverture, jamais réécrit ; modèle actif dans
      `resources/keyboard.toml` : Copier/Couper/Coller, Sél. tout, Annuler,
      Rétablir, Ligne, Tab, Début, Fin, Échap, Suppr, Alt+Tab, Alt+F4,
      Bureau, F5, Chercher,
      ⏯/⏮/⏭, Muet, Vol +/−, Zoom +/−/100, Verrou — réordonnables,
      supprimables, ajout libre avec `hotkey`, `commands` (commandes du DSL
      exécutées sur l'exécuteur comme une macro — préfixe `command:`,
      validées à la lecture, chaîne ou liste) ou `text`, 30 touches max sur
      4 rangées max, chargeur tolérant `services/keyboard_keys.py` : entrées
      fautives ignorées et signalées dans le journal, repli sur les défauts
      si le fichier est illisible) ; `new_row = true` commence une nouvelle
      rangée de touches avant celle-ci (comme `macros.toml`) ; le bloc passe
      sur plusieurs rangées si besoin. Options réellement
      appliquées : `layout` (azerty/qwerty), `scale` (0.5–2.0, défaut 1 =
      grand), `position` (center/bottom/top/left/right) ; changement d'options
      pendant l'affichage = panneau reconstruit. Les réglages par défaut
      viennent de `[keyboard]` de `data/settings.toml` : `position`
      (`bottom` = un peu en bas de l'écran, au-dessus de la barre des
      tâches), `x`/`y` (coordonnées personnalisées en pixels depuis le bord
      gauche/haut, clés absentes = le préréglage s'applique) et
      `center_cursor` (centrer le curseur au milieu du panneau à
      l'ouverture) ; une `position` passée à `keyboard(position=...)`
      reste prioritaire. À l'ouverture le curseur est
      placé au centre du panneau (`DesktopInput.move_absolute`, callback
      `center_cursor`, désactivable par `center_cursor = false`) pour démarrer
      la navigation manette du milieu ; pas de rangée de chiffres
      (demande utilisateur : les nombres passent dans la couche Sym,
      1ʳᵉ rangée au-dessus de a b c d) ; rangée
      spéciale sous les lettres : Maj puis touche Sym (couche one-shot comme
      Maj : toutes les touches du haut affichent alors un chiffre ou un
      symbole —
      ' é è ç à @ € $ % « » < > ( ) { } _ + …,
      tri parmi les 20 plus utiles des anciennes couches,
      `ui/keyboard_overlay.py::_SYM_ROWS`), puis flèches ← → ↑ ↓ juste
      après l'espace (demande utilisateur ; plus d'Échap ni de Suppr sur
      cette rangée, elles sont redevenues des touches du bloc
      `data/keyboard.toml`) — l'espace, qui remplit le reste, est du coup
      plus étroite ; le bloc de raccourcis personnalisés ferme le panneau
      tout en bas. Lié à `r3` et au sélecteur
      (macro `clavier`) dans le profil fourni ; indisponible en `--headless`
      (avertissement, ne bloque jamais).
- [x] Commande `open_root()` : lit l'adresse du navigateur au premier plan
      (UI Automation via PowerShell, `inputs/desktop.py::_foreground_url`),
      la ramène à la racine (`root_url` : `scheme://domaine/`) et l'ouvre dans
      le navigateur par défaut — `youtube.com/watch?v=x` → `youtube.com`.
      Liée à `b` dans `actions/special.toml` du profil fourni.
      Correction (2026-11-29) : Brave et Chrome n'exposent pas toujours
      l'omnibox à UI Automation (URL sans schéma, valeur vide, contrôle
      absent). Les valeurs sans schéma sont désormais acceptées
      (`looks_like_url`, `root_url` rajoute `https://`) et, en dernier
      recours, l'URL est copiée au clavier dans le navigateur reconnu
      (Ctrl+L, Ctrl+C, Échap — presse-papiers texte restitué,
      `inputs/desktop.py::_copied_foreground_url`). La commande ne fait plus
      ouvrir d'onglet : l'onglet courant navigue vers la racine au clavier
      (Ctrl+L, saisie, Entrée).
- [x] Commande `window()` : affiche, masque ou bascule la fenêtre de contrôle
      Joyflow elle-même (`value="toggle|on|off"`). La requête part du thread
      worker de l'exécuteur vers un `WindowControl` thread-safe
      (`services/window_control.py`) : file d'attente + état visible, appliqués
      par la boucle de polling de la fenêtre (`ui/window.py::_poll`, `withdraw`
      /`deiconify` sur le thread Tk uniquement). En `--headless` (ou fenêtre non
      prête), `on`/`toggle` journalisent un avertissement et ne bloquent jamais
      ; `off` réussit toujours. Le contrôle Joy continue en arrière-plan quand
      la fenêtre est masquée.

- [x] Commande `write()` (cycle de sélection type toggle) : une action liée à
      `write(value="a b c d" [, sep=" "])` écrit le premier élément et le
      sélectionne ; rappuyer sur la même touche efface l'élément tapé (autant
      de ⌫ que de caractères) et écrit le suivant, retour au premier après le
      dernier. Toute autre action exécutée valide la sélection (le texte tapé
      reste), la prochaine pression repart du premier élément
      (`RoutineExecutor._write_cycle`, état `_write_armed` déchargé par
      `reset_analog` / `release_all` / changement d'action). Mode `write`
      toggle ajouté au profil `afirst` (`actions/write.toml`) : entrée/sortie
      sur Back, cycles de lettres sur RB/LB/A/B/X/Y, chiffres sur RT, accents
      sur LT/L3, ponctuation sur Start, espace / retour arrière / entrée sur
      le pad. Documenté dans `commands.md` et
      `docs/features.md`.

- [x] Commande `erase_word()` : efface le dernier mot avant le curseur avec
      `Ctrl+Retour arrière` (`count` de 1 à 20 mots, un appui `hotkey` par mot,
      `RoutineExecutor._erase_words`). Documentée dans `commands.md` et
      `docs/features.md`.

## Prochaines étapes suggérées

1. **Valider en réel** : boutons Xbox, clics, drag, molette, volume, hotkey,
   fenêtre de contrôle, exe déployé.
2. **Détection automatique des manettes** : lister les périphériques et choisir
   celui du profil sans éditer gamepad.toml.
3. **Assistant de mapping** : « appuie sur le bouton A » → écrit l'index.
4. **Tray + démarrage minimisé** : icône barre des tâches, quitter proprement.
5. **Rechargement automatique** des TOML (surveillance mtime, option).
6. **Profils par application** (fenêtre active) et modes automatiques.
7. **Précision / accélération avancées** : bouton « slow », double tap, deadzone
   par axe, courbe par direction.
8. **Macros enregistrées** (suite de commandes + timing), en
   complément de `macros.toml` et du sélecteur `macro()`.
9. **I18n FR/EN** de l'interface.
10. **Tests UI** (Playwright) et test matériel semi-automatisé.
11. **Signature de code** et installeur (si distribution).

## Idées hors périmètre v1

- Contrôle d'une seconde machine (client/serveur réseau).
- Reconnaissance vocale locale (testée en push-to-talk faster-whisper, retirée
  : latence perçue trop forte ; il faudrait du streaming temps réel type Vosk).
- Overlay in-game DirectX.
- Support Linux/macOS (le code des inputs est abstrait, mais les implémentations
  sont Windows).
