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
4. Relancer l'app (ou commande `refresh()`).
5. Vérifier le journal (`data/logs/joyflow.log`) : aucune erreur de validation.

## 3. Ajouter un paramètre utilisateur

1. `domain/settings.py` : champ + validation.
2. `resources/settings.toml` : valeur par défaut commentée.
3. Brancher le comportement réel : `ControllerService.on_settings_changed`
   (à chaud) ou le consommateur au prochain usage.
4. Test : `tests/test_settings.py`.

Ne jamais ajouter un réglage qui n'est lu par aucun code.

## 4. Ajouter un élément à la fenêtre de contrôle

1. `src/joyflow/ui/window.py` : widget CustomTkinter dans `run()`, mis à jour
   dans `_refresh_status()` (données de `controller.status()`).
2. Garder la fenêtre minimale : elle pilote, elle ne règle pas (les réglages
   restent dans `data/*.toml`).
3. Test : éviter Tk en test unitaire ; tester la logique du côté contrôleur.

## 5. Déboguer une manette

```powershell
# 1. Vérifier SDL et les index bruts
uv run python -c "import os; os.environ['SDL_VIDEODRIVER']='dummy'; import pygame; pygame.display.init(); pygame.joystick.init(); j=pygame.joystick.Joystick(0); j.init(); print(j.get_name(), j.get_numbuttons(), j.get_numaxes(), [round(j.get_axis(i),2) for i in range(j.get_numaxes())])"

# 2. Appuyer sur les boutons et comparer avec le journal
# 3. Corriger data/<profil>/gamepad.toml puis relancer (ou refresh())
```

Si les gâchettes restent à 0 : `triggers.raw_min = 0.0`.
Si un axe est inversé : `[invert] left_y = true`.

## 6. Tester sans perturber l'instance utilisateur

```powershell
$env:JOYFLOW_DATA_DIR="$env:TEMP\joyflow-agent"
$env:JOYFLOW_OPEN_WINDOW="0"
uv run python -m joyflow --headless --no-hotkeys --no-overlay
```

Le verrou `data/joyflow.lock` est dans le `JOYFLOW_DATA_DIR` séparé : aucune
collision avec l'instance utilisateur. Ne pas tuer les processus Python
inconnus : cibler le PID lancé.

## 7. Rebuild de l'exe

```powershell
.\deploy.bat
.\Joyflow.exe --version
```

Vérifier ensuite `data/logs/joyflow.log`. En cas d'échec de la fenêtre, tester
`--headless` pour isoler le problème UI.
