# Développement

## Installation

```powershell
uv sync
pnpm install --dir frontend
Copy-Item .env.example .env   # si absent
```

`uv sync` crée `.venv` et installe le package en mode éditable. Python 3.11+
est requis ; uv choisit une version compatible.

## Lancer

```powershell
.\dev.bat
```

`dev.bat` ouvre **un seul terminal** : Vite y démarre, puis la fenêtre Joyflow
s'ouvre. Fermer la fenêtre arrête Joyflow et Vite, et le terminal se ferme
avec eux. Aucune fenêtre DevTools n'est ouverte par défaut.

Pour déboguer l'interface, relance avec `--devtools` :

```powershell
uv run python -m joyflow --dev --devtools
```

ou deux terminaux, manuellement :

```powershell
pnpm --dir frontend dev
uv run python -m joyflow --dev
```

Le mode `--dev` charge Vite (HMR). Sans `--dev`, l'app sert
`frontend/dist` (à construire avec `pnpm build`). La fenêtre s'ouvre via
Pywebview ; en cas d'échec, une fenêtre CustomTkinter propose le navigateur.

### Drapeaux CLI

| Drapeau | Effet |
|---|---|
| `--dev` | charge `JOYFLOW_DEV_URL` (Vite) avec attente de 6 s |
| `--devtools` | ouvre la fenêtre avec les outils de développement |
| `--headless`, `--api-only` | pas de fenêtre |
| `--port N` / `--host` | surcharge `.env` |
| `--no-hotkeys` | ne pas enregistrer le raccourci global |
| `--version` | version |

## Variables d'environnement

| Clé | Défaut | Rôle |
|---|---|---|
| `JOYFLOW_HOST` | `127.0.0.1` | écoute API |
| `JOYFLOW_PORT` | `8765` | port API/UI |
| `JOYFLOW_ENV` | `development` | dev/production |
| `JOYFLOW_LOG_LEVEL` | `INFO` | logs console/fichier |
| `JOYFLOW_DATA_DIR` | `<racine>/data` | dossier données (tests) |
| `JOYFLOW_DEV_URL` | `http://127.0.0.1:5173` | Vite |
| `JOYFLOW_OPEN_WINDOW` | `1` | fenêtre ou API seule |
| `JOYFLOW_TICK_HZ` | `125` | fréquence moteur (30..250) |

Une instance existante sur le port fait échouer le démarrage avec un message
explicite (pas de double contrôleur). Pour tester en parallèle :

```powershell
$env:JOYFLOW_PORT="8799"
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

## Frontend

- Modules par page : `frontend/src/pages/*.js`, export `mount(root)` et retour
  d'une fonction de nettoyage.
- `frontend/src/lib/dom.js` construit le DOM sans innerHTML de contenu.
- Thème : variables CSS dans `styles/base.css`, attribut `data-theme`.
- Taille de police : variable `--font-base`, appliquée par `applyAppearance`.
- Pas de framework, pas de build complexe. Vite fait le bundling.
- Toujours vérifier `pnpm build` après une modification UI.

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
- Vite doit écouter sur `127.0.0.1` (voir `frontend/vite.config.js`) : avec
  `localhost`, Windows résout parfois `::1` et l'app, qui sonde
  `http://127.0.0.1:5173`, attend puis retombe sur l'UI compilée.
- `scripts/dev.ps1` démarre Vite dans le terminal courant et le tue quand
  Joyflow se ferme. Si un Vite orphelin occupe encore 5173, le script le
  réutilise s'il répond, sinon affiche l'erreur de port.
- `pynput` et les hotkeys doivent être testés avec un vrai bureau ; les tests
  CI ne peuvent pas valider l'injection Windows.
- Ne jamais appeler `pygame` depuis plusieurs threads.
- Un TOML invalide doit rester non bloquant : conservez la collecte d'erreurs.
- Les fixtures de test réutilisent le même venv : `uv run` est obligatoire.
