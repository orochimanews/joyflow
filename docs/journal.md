# Journal et statistiques

Journal **en mémoire** (aucune base de données) : événements et compteurs
vivent dans le processus et disparaissent à l'arrêt. Classe unique :
`services/journal.py` (`EventJournal`), instanciée par `services/context.py`.

## Contenu

- **Événements** : `log_event(level, category, message, detail)` — niveaux
  `debug`, `info`, `warning`, `error` ; catégories `app`, `joy`, `profile`,
  `mode`, `actions`, `engine`, `settings`... File bornée à 2000 entrées (les
  plus anciennes sont retirées automatiquement, plus de purge à prévoir).
- **Stats d'actions** : `record_action(name)` — incrémenté par
  `RoutineExecutor.submit()` via le callback branché dans
  `ControllerService`. Les actions analogiques ne sont pas comptées
  (sinon 125 mises à jour/seconde).

## Fichier texte optionnel

Par défaut, rien n'est écrit sur disque. Pour obtenir une trace lisible
(débogage, tests), définir la variable d'environnement :

```powershell
$env:JOYFLOW_JOURNAL_FILE = "data/journal.txt"
```

Chaque événement est ajouté en texte brut :

```text
2026-11-29T14:03:02.123Z [info   ] [mode] Mode « défilement » activé
```

Une erreur d'écriture est journalisée mais ne casse jamais le moteur.

## Accès depuis les tests

```python
ctx.journal.recent_events(limit=20)   # événements, du plus récent au plus ancien
ctx.journal.top_actions(limit=6)      # actions les plus déclenchées
```

## Limites

- Tout est perdu à l'arrêt : par conception. Le seul historique persistant
  reste `data/logs/joyflow.log` (logs Python rotatifs).
- Les dates sont des `datetime` UTC en mémoire ; le fichier texte utilise un
  horodatage UTC.
