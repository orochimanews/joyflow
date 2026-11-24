# Bugs, limites et dette

## Limites actuelles (assumées)

- **Un seul backend manette validé en réel** : Xbox One for Windows / SDL2
  (16 boutons, 6 axes, hat). Les manettes PlayStation/Switch passent par le
  même mapping brut, mais leurs index doivent être ajustés via la page Manette.
- **Pas de tray ni de service Windows** : fermer la fenêtre arrête Joyflow.
- **Pas d'overlay, de HUD in-game ou d'injection exclusive** : certains jeux
  protégés (anti-cheat) ignorent les entrées synthétiques.
- **Pas de profils par application** ni de détection du jeu actif.
- **Lecteur de manette unique** : une manette pilotée à la fois.
- **Lecture manette** : `SDL_JOYSTICK_THREAD=1` est requis pour que RawInput
  remonte l'état quand l'app n'a pas le focus ; le backend effectif (XInput,
  RawInput, HIDAPI...) change l'ordre des axes/boutons bruts et est journalisé
  à la connexion.
- **Stats analogiques non comptées** : éviter 125 écritures SQLite/seconde.
- **Rechargement manuel des profils** : aucune surveillance de fichiers.
- **Commentaires de `settings.toml` perdus** à l'enregistrement UI.
- **Pas de migration SQLite** : `create_all` ne modifie pas une table existante.
- **UI en français uniquement** ; pas de sélecteur de langue.
- **Raccourcis d'onglets fixes** : `Ctrl+1` à `Ctrl+7` / `Ctrl+9` (non
  personnalisables pour l'instant ; seul le raccourci global Joy l'est).
- **Pas de test automatisé réel** de l'injection Windows/SDL ; la validation
  matérielle reste manuelle.
- **`sleep` bloque la chaîne concernée** (worker), pas le curseur ; une chaîne
  très longue retarde les actions suivantes.
- **Raccourci global** : peut entrer en conflit avec un autre logiciel ; aucun
  mécanisme de résolution automatique.
- **Fenêtre Pywebview** : si WebView2 est absent, fallback navigateur
  uniquement.

## Dette / incidents à surveiller

- `ControllerService.start()` ne vérifie pas que le thread a survécu à une
  erreur d'initialisation SDL ; `last_error` est exposé mais l'UI ne propose pas
  encore de redémarrage du moteur.
- Les erreurs d'un fichier TOML sont visibles sur Accueil/Actions, mais la page
  Manette n'affiche que le mapping.
- Pas de test front automatisé : le build Vite valide la syntaxe, pas le rendu.
- La taille de police > 18 peut allonger fortement certains libellés ; le layout
  est fluide mais à vérifier visuellement.
- `pygame.event.pump()` peut échouer sur des builds SDL particuliers ; le
  lecteur continue en espérant la mise à jour, sans certitude.

## Signaler un bug

1. Reproduire, noter l'heure.
2. Ouvrir la page Journal (niveau erreur) et `data/logs/joyflow.log`.
3. Vérifier `data/<profil>/*.toml` (page Actions pour les erreurs de validation).
4. Ajouter les étapes et le modèle de manette.
