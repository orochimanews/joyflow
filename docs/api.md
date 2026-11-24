# API locale

Base : `http://127.0.0.1:8765/api` (port `JOYFLOW_PORT`). Pas d'authentification :
le serveur écoute sur la boucle locale. CORS limité aux origines
`http://localhost:<port>` et `http://127.0.0.1:<port>` pour Vite.

Documentation interactive : `/api/docs`.

## Statut et contrôle

| Méthode | Route | Corps / réponse |
|---|---|---|
| GET | `/api/health` | `{status, app:"joyflow", version, uptime_s}` |
| GET | `/api/status` | état complet (Joy, mode, profil, manette, erreurs, hotkey, uptime) |
| POST | `/api/joy` | `{enabled: bool}` → `{joy_enabled}` |
| POST | `/api/joy/toggle` | → `{joy_enabled}` |
| POST | `/api/mode` | `{name}` → `{mode}` (400 si inconnu) |
| GET | `/api/gamepad` | snapshot brut : `connected, name, buttons[], axes[], hat, mapping, error` |
| GET | `/api/stats?limit=` | `{top_actions:[{name,count,last_used_at}]}` |

`/api/status` contient notamment `config_errors` (profil), `config_warnings`,
`drag_active`, `desktop_available`, `tick_hz`, `hotkey.{configured,error}`.

## Profils et actions

| Méthode | Route | Corps / réponse |
|---|---|---|
| GET | `/api/profiles` | liste + `active` |
| POST | `/api/profiles` | `{name, from_profile="afirst", activate=true}` |
| POST | `/api/profiles/reload` | relit le profil actif |
| POST | `/api/profiles/{name}/activate` | charge et enregistre le profil |
| DELETE | `/api/profiles/{name}` | refuse le profil actif et `afirst` |
| GET | `/api/profile` | détail : modes, mapping, erreurs |
| GET | `/api/actions` | actions du profil, commandes brutes, erreurs |
| GET | `/api/commands` | catalogue des commandes + schéma des paramètres |
| GET | `/api/macros` | macros du profil actif : `name`, `label`, `commands`, `errors` |
| GET | `/api/overlay` | session du sélecteur de macros : `{open, profile, macros:[{name,label}]}` (introspection) |
| POST | `/api/overlay/select` | `{name}` : choisit la macro, ferme le panneau et l'exécute (400 si fermé/inconnu) |
| POST | `/api/overlay/cancel` | referme le sélecteur sans exécuter |
| POST | `/api/profiles/{name}/open` | ouvre le dossier dans l'Explorateur |
| POST | `/api/profiles/{name}/open-file` | `{path}` : tout `*.toml` du profil, y compris `actions/<fichier>.toml` |

## Paramètres, journal, système

| Méthode | Route | Corps / réponse |
|---|---|---|
| GET | `/api/settings` | `{settings, paths, hotkey_status, load_error}` |
| PUT | `/api/settings` | patch partiel `{ui?, app?, cursor?, hotkeys?}` |
| POST | `/api/app/refresh` | recharge le profil actif et réapplique les réglages → statut (400 si échec) |
| POST | `/api/app/restart` | redémarre Joyflow → `{restarting:true}` (503 si gestionnaire absent) |
| POST | `/api/app/quit` | ferme Joyflow → `{quitting:true}` (503 si gestionnaire absent) |
| GET | `/api/logs?limit=&level=` | `{events}` (tri décroissant) |
| POST | `/api/system/open-data` | ouvre `data/` |
| POST | `/api/system/open-file` | `{path}` limité à `data/` et extensions `.toml/.md/.json` |

`PUT /api/settings` fusionne récursivement : envoyer seulement
`{"ui":{"theme":"light"}}` ne touche ni la police ni le profil actif. Champs
`ui` : `theme` (`dark|light`), `font_size` (13..20). `app` : `profile`,
`joy_on_start`. `cursor` : `speed` multiplicateur 0.25..4.0 (appliqué en direct
à la vitesse des actions `move()`), `x_ratio` ratio horizontal/vertical
0.25..4.0, défaut 1.0 (1.5 = 1,5× plus rapide en largeur, hauteur inchangée ;
`move()` uniquement). `hotkeys.toggle_joy` : chaîne pynput,
vide = désactivé.

## Erreurs

- `400` : règle métier (mode/profil inconnu, suppression interdite, fichier
  hors data).
- `422` : validation Pydantic.
- `500` : erreur interne journalisée ; réponse générique.
- Les messages sont en français et destinés à l'UI.

## Frontend

- Dev : Vite proxifie `/api` vers `http://127.0.0.1:${JOYFLOW_PORT}`.
- Prod : FastAPI monte `frontend/dist` sur `/` (fichiers statiques).
- Le front utilise `fetch` (voir `frontend/src/api.js`) et convertit les dates
  UTC en heure locale.
