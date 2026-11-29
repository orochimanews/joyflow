# Architecture

## Vue d'ensemble

```text
┌──────── Fenêtre de contrôle (CustomTkinter) ─────┐
│ Joy on/off, mode courant, manette, quitter       │
└───────────────▲──────────────────────────────────┘
                │ status() (polling 500 ms, en mémoire)
┌───────────────┴──── Services ────────────────────┐
│ ControllerService (thread 125 Hz, état global)   │
│  ├── Engine (edges, modes, hold, analog)         │
│  ├── RoutineExecutor (queue + thread actions)    │
│  ├── ProfileStore / SettingsStore (TOML)         │
│  ├── EventJournal (mémoire)                      │
│  └── GlobalHotkeyManager (pynput)                │
└───────┬───────────────────────────┬──────────────┘
        │                           │
 PyGameGamepad (SDL2)        PynputDesktop (SendInput)
        │                           │
     manette                     souris/clavier Windows
```

Les overlays (carré de mode, sélecteur de macros, clavier virtuel) sont des
fenêtres Tk indépendantes, chacun sur son thread.

## Couches

- `domain/` : logique pure, aucune I/O OS. Boutons canoniques, parseur de
  commandes, modèles de profil, maths du pointeur, machine à états `Engine`.
- `inputs/` : adaptateurs matériels. `PyGameGamepad` (SDL2, index bruts →
  noms canoniques), `PynputDesktop`, `FakeDesktop`/`FakeGamepad` pour tests.
- `services/` : orchestration, threads, persistance, fichiers TOML, hotkey,
  verrou mono-instance.
- `ui/` : fenêtre de contrôle CustomTkinter et overlays Tk (carré de mode,
  sélecteur de macros, clavier virtuel).

## Threads et responsabilités

| Thread | Rôle |
|---|---|
| principal | fenêtre de contrôle (boucle Tk), cycle de vie |
| `joyflow-controller` | poll manette 125 Hz, `Engine.update()` |
| `joyflow-actions` | exécution séquentielle des chaînes de boutons (`sleep` inclus) |
| pynput listener | raccourci global |
| threads d'overlays | carré de mode, sélecteur de macros, clavier virtuel |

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
6. `EventJournal` garde les événements importants et les statistiques
   d'actions en mémoire.

## Verrouillage

- `Engine._lock` protège mode/joy/profil pendant un tick.
- `ControllerService._lock` protège les références moteur/profil/manette.
- `RoutineExecutor._lock` protège drag, boutons maintenus et état analogique.
- Les opérations qui touchent le bureau restent courtes ; aucun appel externe
  n'est fait en tenant un verrou croisé moteur + service.

## Instance unique

Un seul contrôle souris/clavier doit être actif : `SingleInstanceLock` prend un
verrou exclusif (`msvcrt.locking`) sur `data/joyflow.lock` pendant toute la vie
du processus. Un second démarrage échoue avec un message explicite ; le verrou
est libéré par l'OS même après un crash. `restart()` relance avec
`--delay-start` et une fenêtre de réessai de 8 s.

## Points de substitution

- Lecteur manette : implémenter `GamepadReader` et injecter via
  `build_context(gamepad_factory=...)`.
- Backend souris/clavier : implémenter `DesktopInput` et injecter via
  `desktop_factory=...`.
- Journal : `EventJournal` centralise événements et stats ; un autre support
  (fichier, base) demanderait de réécrire cette classe et `services/context.py`.

## Décisions structurantes

Voir [decisions.md](decisions.md) : pygame/SDL2, pynput, CustomTkinter,
TOML lu vs réécrit, DSL de commandes, thread dédié, PyInstaller one-file.
