# Développement

## Installation

```powershell
uv sync
Copy-Item .env.example .env   # si absent
```

`uv sync` crée `.venv` et installe le package en mode éditable. Python 3.11+
est requis ; uv choisit une version compatible.

## Lancer

```powershell
.\dev.bat
```

`dev.bat` synchronise les dépendances puis ouvre la fenêtre de contrôle
Joyflow. Fermer la fenêtre arrête Joyflow et le terminal se ferme avec elle.

Pour lancer sans la fenêtre (moteur seul, utile pour les tests) :

```powershell
uv run python -m joyflow --headless --no-hotkeys
```

### Drapeaux CLI

| Drapeau | Effet |
|---|---|
| `--headless` | pas de fenêtre de contrôle (le carré de mode s'affiche quand même) |
| `--no-hotkeys` | ne pas enregistrer le raccourci global |
| `--no-overlay` | ne pas afficher le carré de mode |
| `--version` | version |

## Variables d'environnement

| Clé | Défaut | Rôle |
|---|---|---|
| `JOYFLOW_ENV` | `development` | dev/production |
| `JOYFLOW_LOG_LEVEL` | `INFO` | logs console/fichier |
| `JOYFLOW_DATA_DIR` | `<racine>/data` | dossier données (tests) |
| `JOYFLOW_OPEN_WINDOW` | `1` | fenêtre de contrôle ou moteur seul |
| `JOYFLOW_TICK_HZ` | `125` | fréquence moteur (30..250) |

Une instance déjà lancée fait échouer le démarrage avec un message explicite
(verrou `data/joyflow.lock`), pas de double contrôleur. Pour tester en
parallèle, utilise un `JOYFLOW_DATA_DIR` différent :

```powershell
$env:JOYFLOW_DATA_DIR="$env:TEMP\joyflow-test"
uv run python -m joyflow --headless --no-hotkeys
```

## Tests

```powershell
uv run pytest
uv run pytest tests/test_engine.py -k hold
uv run ruff check src tests
```

La suite n'envoie aucune entrée réelle : `FakeDesktop`, `FakeGamepad`, dossier
data temporaire, hotkeys désactivés. Les tests d'intégration démarrent un vrai
thread contrôleur (125 Hz) avec ces faux périphériques.

## Fenêtre et UI

- `ui/window.py` : fenêtre de contrôle CustomTkinter (commutateur Joy, mode
  courant, état manette). Polling `after()` 500 ms, aucun thread dédié.
- Les réglages se font **uniquement** dans `data/*.toml` ; `refresh()`
  recharge le profil et les réglages à chaud.
- Thème et taille de police de la fenêtre : `[ui]` dans `data/settings.toml`.

## Pièges connus

- `pygame` doit pomper les événements avec un sous-système vidéo initialisé :
  le lecteur force `SDL_VIDEODRIVER=dummy`. Ne le retire pas.
- Manette : le lecteur force `SDL_JOYSTICK_THREAD=1`. Sans ce thread, SDL ne
  dispatche jamais les messages `WM_INPUT` des paquets RawInput (le driver
  vidéo `dummy` ne pompe pas de messages Win32) et la manette paraît figée dès
  qu'une autre fenêtre a le focus. Ne le retire pas.
- Manette : `SDL_JOYSTICK_RAWINPUT` et `SDL_JOYSTICK_WGI` changent le mapping
  brut (axes/boutons) exposé par SDL. Ne force pas XInput sans revoir
  `gamepad.toml` ; `scripts/gamepad_focus_probe.py` aide à diagnostiquer un
  problème de lecture en arrière-plan.
- Tk et les threads : chaque overlay crée son propre `Tk()` sur son thread ;
  la fenêtre principale vit sur le thread principal. Ne crée jamais de widget
  depuis un autre thread.
- `pynput` et les hotkeys doivent être testés avec un vrai bureau ; les tests
  CI ne peuvent pas valider l'injection Windows.
- Ne jamais appeler `pygame` depuis plusieurs threads.
- Un TOML invalide doit rester non bloquant : conservez la collecte d'erreurs.
- Les fixtures de test réutilisent le même venv : `uv run` est obligatoire.
