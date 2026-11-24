# Base de données

SQLite locale : `data/joyflow.db` (ignorée par git). ORM : SQLModel / SQLAlchemy.
Le schéma est créé au démarrage via `SQLModel.metadata.create_all` : pas encore
d'Alembic. Une évolution destructive nécessitera une migration ou une remise à
zéro documentée.

## Tables

### `event_log`

| Colonne | Type | Notes |
|---|---|---|
| `id` | INTEGER PK | auto |
| `created_at` | DATETIME | UTC, indexé |
| `level` | TEXT | `debug`, `info`, `warning`, `error` |
| `category` | TEXT | `app`, `joy`, `profile`, `mode`, `actions`, `engine`, `settings`... |
| `message` | TEXT | message lisible (français UI) |
| `detail` | TEXT NULL | contexte, liste d'erreurs |

Écrit par `Database.log_event()`. L'API renvoie les dates en UTC ISO ; le front
les convertit dans le fuseau local via `Intl.DateTimeFormat`.

### `action_stat`

| Colonne | Type | Notes |
|---|---|---|
| `name` | TEXT PK | nom unique de l'action |
| `count` | INTEGER | nombre de déclenchements (boutons seulement) |
| `last_used_at` | DATETIME NULL | UTC |

Incrémenté par `RoutineExecutor.submit()` via le callback
`Database.record_action`. Les actions analogiques ne sont pas comptées (sinon
125 écritures/seconde).

## Accès concurrents

- `check_same_thread=False` + `threading.Lock` pour les écritures.
- WAL activé au démarrage (lectures UI pendant les écritures).
- Chaque opération ouvre une session courte.
- Une erreur d'écriture est journalisée mais ne casse jamais le moteur.

## Requêtes utiles

```powershell
# Derniers événements
uv run python -c "from joyflow.services.database import Database; from pathlib import Path; print(Database(Path('data/joyflow.db')).recent_events(10))"

# Réinitialiser les stats et le journal (application fermée)
Remove-Item data\joyflow.db*
```

La suppression est sans danger : le fichier est recréé au prochain lancement.
Les profils et réglages restent dans les TOML.

## Limites

- Pas de purge automatique : `event_log` grossit lentement. Prévoir une purge
  si l'usage devient intensif.
- Pas de migrations versionnées.
- Les détails sont du texte (souvent du JSON ou des messages joints), pas un
  schéma typé.
