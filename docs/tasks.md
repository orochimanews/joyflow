# Tâches

## Terminé (v0.1)

- [x] Backend FastAPI, CLI, configuration `.env`, logs rotatifs.
- [x] Lecteur SDL2/pygame avec mapping TOML, hotplug, gâchettes normalisées.
- [x] Moteur : press/release/hold/analog, modes, actions globales, seuils.
- [x] Commandes : click, down/up, drag, move, scroll, scroll_steps, key, text,
      sleep, mode, joy, profile, open, volume, media, log.
- [x] Backend pynput + fallback indisponible + `release_all` sécurisé.
- [x] Profils TOML, copie, activation, suppression protégée, erreurs non
      bloquantes.
- [x] Settings TOML, patch partiel, thème, police, Joy au démarrage, hotkey.
- [x] SQLite : journal d'événements, stats d'actions.
- [x] UI : 7 pages, navigation sticky, menu mobile, thèmes, toasts, modales,
      raccourcis Chrome, responsive, stepper de police.
- [x] Page Manette temps réel (index bruts, axes, hat, mapping).
- [x] Icône, dev.bat, deploy.bat, spec PyInstaller, raccourci.
- [x] Documentation utilisateur + agent + docs/.
- [x] 80 tests pytest, build Vite, smoke API.
- [x] Validation navigateur des 7 pages (aucune erreur console, pas d'overflow).
- [x] Fenêtre Pywebview réelle (icône .ico corrigée).
- [x] Build exe PyInstaller et raccourci racine.
- [x] Exe packagé validé : API headless, UI embarquée (`/assets` 200), fenêtre.

## Prochaines étapes suggérées

1. **Valider en réel** : boutons Xbox, clics, drag, molette, volume, hotkey,
   fenêtre Pywebview, exe déployé.
2. **Détection automatique des manettes** : lister les périphériques et choisir
   celui du profil depuis l'UI, sans éditer gamepad.toml.
3. **Assistant de mapping** : « appuie sur le bouton A » → écrit l'index.
4. **Tray + démarrage minimisé** : icône barre des tâches, quitter proprement.
5. **Rechargement automatique** des TOML (surveillance mtime, option).
6. **Profils par application** (fenêtre active) et modes automatiques.
7. **Précision / accélération avancées** : bouton « slow », double tap, deadzone
   par axe, courbe par direction.
8. **Macros enregistrées** depuis l'UI (suite de commandes + timing).
9. **I18n FR/EN** de l'interface.
10. **Migrations SQLite** et purge du journal.
11. **Tests UI** (Playwright) et test matériel semi-automatisé.
12. **Signature de code** et installeur (si distribution).

## Idées hors périmètre v1

- Contrôle d'une seconde machine (client/serveur réseau).
- Reconnaissance vocale locale.
- Overlay in-game DirectX.
- Support Linux/macOS (le code des inputs est abstrait, mais les implémentations
  sont Windows).
