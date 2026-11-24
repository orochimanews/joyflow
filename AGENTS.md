# AGENTS.md — point d'entrée développeur / agent

Joyflow contrôle Windows avec une manette : curseur, clics, drag, molette,
clavier, volume, modes et profils TOML. UI web locale dans une fenêtre
Pywebview, backend FastAPI, SQLite pour le journal.

## Démarrage express

```powershell
uv sync
pnpm install --dir frontend
uv run pytest            # 80 tests, ~3 s
uv run python -m joyflow --headless --port 8799 --no-hotkeys   # test agent
```

`dev.bat` lance Vite + l'application avec fenêtre. Ne jamais supposer que le
port 8765 est libre : une instance utilisateur peut tourner. Utilise
`JOYFLOW_PORT` / `--port` et `JOYFLOW_DATA_DIR` pour les tests.

## Règles importantes

- Code, identifiants et commentaires en **anglais**. Textes UI, erreurs
  utilisateur et documentation en **français**.
- Les profils (`data/<profil>/*.toml`) sont **lus**, jamais réécrits par l'UI,
  sauf `data/settings.toml` (géré par l'app). Ne perds pas cette séparation.
- Toute commande qui déplace/clique doit passer par `DesktopInput`
  (`inputs/desktop.py`) pour rester remplaçable et testable.
- Le moteur (`domain/engine.py`) ne touche jamais l'OS. Il appelle un
  `EngineRuntime` injecté.
- Désactiver Joy, perdre la manette ou planter le thread doit toujours appeler
  `RoutineExecutor.release_all()` (évite une souris bloquée en drag).
- `SETTINGS PUT` est un patch partiel : `schemas.py` + `deep_merge`. Ne renvoie
  pas un objet `app` complet depuis l'UI, sinon le profil actif peut changer.
- Un fichier TOML invalide ne doit pas empêcher le démarrage : erreurs
  collectées, affichées, actions fautives ignorées.
- Pas de paramètre UI décoratif : chaque réglage doit être réellement appliqué.
- Éviter les gros fichiers : un module = une responsabilité.

## Architecture en 10 secondes

```text
pygame/SDL2 ──> PyGameGamepad ──> Engine ──> RoutineExecutor ──> pynput
                                  │                    │
                          data/<profil>/*.toml        SQLite (logs/stats)
                                  │
               FastAPI (127.0.0.1:8765) <── Vite/Vanilla JS (Pywebview)
```

Threads : un thread contrôleur (125 Hz), un worker de chaînes d'actions, le
serveur uvicorn, le listener de raccourci global et l'UI.

## Fichiers clés

| Sujet | Fichier |
|---|---|
| Commandes / DSL | `src/joyflow/domain/commands.py` |
| Registre des boutons | `src/joyflow/domain/buttons.py` |
| Moteur appui/mode/analogique | `src/joyflow/domain/engine.py` |
| Exécution des commandes | `src/joyflow/services/executor.py` |
| Profils TOML | `src/joyflow/services/profile_store.py` |
| État global / thread | `src/joyflow/services/controller_service.py` |
| Carré de mode overlay | `src/joyflow/ui/overlay.py` |
| API | `src/joyflow/api/` |
| UI web | `frontend/src/` |
| Profil par défaut | `src/joyflow/resources/profiles/afirst/` |
| Scripts exe | `joyflow.spec`, `deploy.bat`, `scripts/` |

## Boucles de travail

**Ajouter une commande** : `commands.py` (spec) → `executor.py` (exécution) →
tests → `commands.md`. Les commandes analogiques doivent être ajoutées à
`ANALOG_COMMANDS` (automatique via `CommandSpec.analog`).

**Ajouter une page UI** : nouveau module `frontend/src/pages/x.js` exportant
`mount(root)` qui retourne une fonction de nettoyage (timers/listeners) →
route dans `frontend/src/main.js` → styles → `pnpm build`.

**Toucher au schéma de données** : mettre à jour `domain/profile.py`,
`profile_store.py`, les TOML de `resources/`, les tests et `docs/database.md`.

## Vérifications avant commit

```powershell
uv run ruff check src tests
uv run pytest
pnpm --dir frontend build
```

## Documentation

Index complet dans `docs/` : architecture, api, database, development,
deployment, tasks, decisions, bugs, skills, features. Mets à jour
`docs/features.md` et `docs/tasks.md` quand une fonctionnalité change. Pour un
sujet complexe, préfère un nouveau fichier dans `docs/` plutôt qu'un AGENTS.md
obèse.

## Limites connues

Voir `docs/bugs.md`. Les plus importantes : validation matérielle uniquement
sur Xbox One / SDL2, pas de tray, `sleep` bloque seulement sa chaîne, les stats
ne comptent pas les actions analogiques, les commentaires de
`settings.toml` sont perdus à l'enregistrement UI.
