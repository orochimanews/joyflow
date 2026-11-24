# Architecture

## Vue d'ensemble

```text
┌──────────────── UI (Pywebview) ────────────────┐
│ Vite + Vanilla JS (frontend/src)               │
│ pages/*.js (dashboard, manette, actions, ...)  │
└───────────────▲────────────────────────────────┘
                │ HTTP JSON (127.0.0.1:PORT)
┌───────────────┴──── FastAPI (api/) ────────────┐
│ routes/status.py  routes/profiles.py           │
│ routes/settings.py  schemas.py  deps.py        │
└───────────────▲────────────────────────────────┘
                │
┌───────────────┴──── Services ──────────────────┐
│ ControllerService (thread 125 Hz, état global) │
│  ├── Engine (edges, modes, hold, analog)       │
│  ├── RoutineExecutor (queue + thread actions)  │
│  ├── ProfileStore / SettingsStore (TOML)       │
│  ├── Database (SQLModel/SQLite)                │
│  └── GlobalHotkeyManager (pynput)              │
└───────┬───────────────────────────┬────────────┘
        │                           │
 PyGameGamepad (SDL2)        PynputDesktop (SendInput)
        │                           │
     manette                     souris/clavier Windows
```

## Couches

- `domain/` : logique pure, aucune I/O OS. Boutons canoniques, parseur de
  commandes, modèles de profil, maths du pointeur, machine à états `Engine`.
- `inputs/` : adaptateurs matériels. `PyGameGamepad` (SDL2, index bruts →
  noms canoniques), `PynputDesktop`, `FakeDesktop`/`FakeGamepad` pour tests.
- `services/` : orchestration, threads, persistance, fichiers TOML, hotkey.
- `api/` : FastAPI, validation Pydantic, montage du build Vite.
- `ui/` : fenêtre Pywebview, serveur uvicorn, secours CustomTkinter.
- `frontend/` : SPA sans framework, routeur par hash, modules par page.

## Threads et responsabilités

| Thread | Rôle |
|---|---|
| principal | fenêtre Pywebview, cycle de vie |
| `joyflow-api` | uvicorn |
| `joyflow-controller` | poll manette 125 Hz, `Engine.update()` |
| `joyflow-actions` | exécution séquentielle des chaînes de boutons (`sleep` inclus) |
| pynput listener | raccourci global |
| UI web | requêtes HTTP, polling statut 1,5 s |

Les mouvements analogiques sont exécutés **inline** dans le thread contrôleur
(ils ont besoin du dernier vecteur à chaque tick). Les chaînes de boutons sont
mises en file pour qu'un `sleep` ne fige pas la manette.

## Flux d'une action

1. SDL met à jour l'état via `pygame.event.pump()` (driver vidéo `dummy`).
2. `PyGameGamepad.poll()` mappe boutons/axes/hat et normalise les gâchettes.
3. `Engine.update()` calcule les fronts appui/relâchement, applique le mode
   courant et les actions globales, gère les répétitions `hold`.
4. Bouton : `RoutineExecutor.submit()` (queue) → commandes → `DesktopInput`.
   Analogique : `RoutineExecutor.analog()` → maths de vitesse → mouvements.
5. Les commandes `mode`, `profile`, `joy` rappellent `ControllerService`.
6. SQLite enregistre les événements importants et les statistiques d'actions.

## Verrouillage

- `Engine._lock` protège mode/joy/profil pendant un tick.
- `ControllerService._lock` protège les références moteur/profil/manette.
- `RoutineExecutor._lock` protège drag, boutons maintenus et état analogique.
- Les opérations qui touchent le bureau restent courtes ; aucun appel externe
  n'est fait en tenant un verrou croisé moteur + service.

## Points de substitution

- Lecteur manette : implémenter `GamepadReader` et injecter via
  `build_context(gamepad_factory=...)`.
- Backend souris/clavier : implémenter `DesktopInput` et injecter via
  `desktop_factory=...`.
- UI : le backend ne sert que des fichiers statiques + JSON ; une autre UI peut
  consommer l'API.
- Base : `Database` isole SQLModel ; une autre base demanderait de réécrire
  cette classe et `services/context.py`.

## Décisions structurantes

Voir [decisions.md](decisions.md) : pygame/SDL2, pynput, FastAPI + Pywebview,
TOML lu vs réécrit, DSL de commandes, thread dédié, PyInstaller one-file.
