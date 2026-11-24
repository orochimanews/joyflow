# Workflows réutilisables

## 1. Ajouter une commande

1. `src/joyflow/domain/commands.py` : ajouter une `CommandSpec` dans `COMMANDS`
   (nom, résumé FR, catégorie, exemple, paramètres avec bornes, `analog`).
2. `src/joyflow/services/executor.py` : brancher `_execute()` (ou `analog()` si
   commande analogique).
3. Si la commande touche le bureau, ajouter la méthode à `DesktopInput`,
   `PynputDesktop`, `FakeDesktop`, `UnavailableDesktop`.
4. Tests : `tests/test_commands.py` (parsing) + `tests/test_executor.py`
   (comportement).
5. Documenter dans `commands.md` et `docs/features.md`.

## 2. Ajouter un mode ou une action au profil par défaut

1. Éditer `src/joyflow/resources/profiles/afirst/profile.toml` (modes).
2. Ajouter les blocs `[[action]]` dans `actions/main.toml` ou un autre fichier
   `actions/*.toml` avec `mode = "..."`. `button` est facultatif : vide ou
   absent, l'action reste non liée (jamais déclenchée par la manette).
   Pour une action valable dans tous les modes : `mode = "all"` (alias de `"*"`).
3. Copier vers `data/afirst/` (le runtime lit `data/`, pas `resources/`).
4. Recharger via l'UI ou relancer l'app.
5. Vérifier : page Actions (aucune erreur), page Manette (bouton correct).

## 3. Ajouter un paramètre utilisateur

1. `domain/settings.py` : champ + validation.
2. `resources/settings.toml` : valeur par défaut commentée.
3. `api/schemas.py` : patch partiel si le champ est modifiable via l'UI.
4. Frontend : contrôle réel dans `pages/settings.js` + `applyAppearance` si
   visuel.
5. Test : `tests/test_settings.py` + `tests/test_api.py` (patch partiel).

Ne jamais afficher un réglage qui n'est lu par aucun code.

## 4. Ajouter une page UI

1. Créer `frontend/src/pages/ma-page.js` avec `export function mount(root)` et
   retourner un cleanup.
2. Router : entrée dans `ROUTES` de `frontend/src/main.js` (icône, titre).
3. Icône dans `frontend/src/lib/icons.js` si nécessaire.
4. Styles dans `frontend/src/styles/pages.css`.
5. `pnpm --dir frontend build`, tester le responsive et les raccourcis.

## 5. Déboguer une manette

```powershell
# 1. Vérifier SDL et les index bruts
uv run python -c "import os; os.environ['SDL_VIDEODRIVER']='dummy'; import pygame; pygame.display.init(); pygame.joystick.init(); j=pygame.joystick.Joystick(0); j.init(); print(j.get_name(), j.get_numbuttons(), j.get_numaxes(), [round(j.get_axis(i),2) for i in range(j.get_numaxes())])"

# 2. Appuyer sur les boutons et comparer avec la page Manette
# 3. Corriger data/<profil>/gamepad.toml puis Recharger
```

Si les gâchettes restent à 0 : `triggers.raw_min = 0.0`.
Si un axe est inversé : `[invert] left_y = true`.

## 6. Tester sans perturber l'instance utilisateur

```powershell
$env:JOYFLOW_PORT="8799"
$env:JOYFLOW_DATA_DIR="$env:TEMP\joyflow-agent"
$env:JOYFLOW_OPEN_WINDOW="0"
uv run python -m joyflow --headless --no-hotkeys
curl http://127.0.0.1:8799/api/status
```

Ne pas tuer les processus Python inconnus : cibler le PID lancé ou le port.

## 7. Rebuild de l'exe

```powershell
.\deploy.bat
.\Joyflow.exe --version
```

Vérifier ensuite `data/logs/joyflow.log`. En cas d'échec Pywebview, tester
`--headless` pour isoler le problème UI.
