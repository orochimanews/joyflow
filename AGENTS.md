# AGENTS.md — point d'entrée développeur / agent

Joyflow contrôle Windows avec une manette : curseur, clics, drag, molette,
clavier, volume, modes et profils TOML. Petite fenêtre de contrôle
CustomTkinter, backend purement local (pas de serveur web), SQLite pour le
journal.

## Démarrage express

```powershell
uv sync
uv run pytest            # tests, ~3 s
uv run python -m joyflow --headless --no-hotkeys   # moteur seul (agent)
```

`dev.bat` synchronise les dépendances et ouvre la fenêtre. Ne jamais supposer
qu'un port est libre : il n'y a plus de port. Une seule instance est garantie
par le verrou `data/joyflow.lock` ; utilise `JOYFLOW_DATA_DIR` pour un test
isolé.

## Règles importantes

- Code, identifiants et commentaires en **anglais**. Textes UI, erreurs
  utilisateur et documentation en **français**.
- Les profils (`data/<profil>/*.toml`) sont **lus**, jamais réécrits par l'app,
  sauf `data/settings.toml` (réécrit lors d'un changement de profil).
- Toute commande qui déplace/clique doit passer par `DesktopInput`
  (`inputs/desktop.py`) pour rester remplaçable et testable.
- Le moteur (`domain/engine.py`) ne touche jamais l'OS. Il appelle un
  `EngineRuntime` injecté.
- Désactiver Joy, perdre la manette ou planter le thread doit toujours appeler
  `RoutineExecutor.release_all()` (évite une souris bloquée en drag).
- Un fichier TOML invalide ne doit pas empêcher le démarrage : erreurs
  collectées, affichées, actions fautives ignorées.
- Pas de réglage décoratif : chaque paramètre doit être réellement appliqué.
- Éviter les gros fichiers : un module = une responsabilité.
- La fenêtre (`ui/window.py`) pilote, elle ne règle pas : pas de formulaire de
  préférences. Les réglages restent dans `data/*.toml`.
- Tk et les threads : chaque overlay crée son propre `Tk()` sur son thread ;
  ne crée jamais de widget depuis un autre thread.

## Architecture en 10 secondes

```text
pygame/SDL2 ──> PyGameGamepad ──> Engine ──> RoutineExecutor ──> pynput
                                  │                    │
                          data/<profil>/*.toml        SQLite (logs/stats)
                                  │
        CustomTkinter (fenêtre de contrôle) + overlays Tk (carré, macros, clavier)
```

Threads : un thread contrôleur (125 Hz), un worker de chaînes d'actions, la
fenêtre principale (boucle Tk), les threads d'overlays et le listener de
raccourci global.

## Fichiers clés

| Sujet | Fichier |
|---|---|
| Commandes / DSL | `src/joyflow/domain/commands.py` |
| Registre des boutons | `src/joyflow/domain/buttons.py` |
| Moteur appui/mode/analogique | `src/joyflow/domain/engine.py` |
| Exécution des commandes | `src/joyflow/services/executor.py` |
| Profils TOML | `src/joyflow/services/profile_store.py` |
| État global / thread | `src/joyflow/services/controller_service.py` |
| Instance unique | `src/joyflow/services/single_instance.py` |
| Carré de mode overlay | `src/joyflow/ui/overlay.py` |
| Fenêtre de contrôle | `src/joyflow/ui/window.py` |
| Profil par défaut | `src/joyflow/resources/profiles/afirst/` |
| Scripts exe | `joyflow.spec`, `deploy.bat`, `scripts/` |

## Boucles de travail

**Ajouter une commande** : `commands.py` (spec) → `executor.py` (exécution) →
tests → `commands.md`. Les commandes analogiques doivent être ajoutées à
`ANALOG_COMMANDS` (automatique via `CommandSpec.analog`).

**Ajouter un élément à la fenêtre** : widget dans `ui/window.py` `run()`,
rafraîchi dans `_refresh_status()` depuis `controller.status()`. Garder la
fenêtre minimale.

**Toucher au schéma de données** : mettre à jour `domain/profile.py`,
`profile_store.py`, les TOML de `resources/`, les tests et `docs/database.md`.

## Vérifications avant commit

```powershell
uv run ruff check src tests
uv run pytest
```

## Documentation

Index complet dans `docs/` : architecture, database, development, deployment,
tasks, decisions, bugs, skills, features. Mets à jour `docs/features.md` et
`docs/tasks.md` quand une fonctionnalité change. Pour un sujet complexe,
préfère un nouveau fichier dans `docs/` plutôt qu'un AGENTS.md obèse.

## Limites connues

Voir `docs/bugs.md`. Les plus importantes : validation matérielle uniquement
sur Xbox One / SDL2, pas de tray, `sleep` bloque seulement sa chaîne, les stats
ne comptent pas les actions analogiques, les commentaires de `settings.toml`
sont perdus à chaque réécriture par l'app.
