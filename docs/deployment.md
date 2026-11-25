# Déploiement

## Commande

```powershell
.\deploy.bat
```

Par défaut le build est **incrémental** : l'étape PyInstaller est sautée si
les sources sont plus anciennes que l'exe (comparaison de dates via
`scripts/uptodate.ps1`).

```powershell
.\deploy.bat       # incrémental : ne reconstruit que si nécessaire
.\deploy.bat full  # force tout : cache PyInstaller nettoyé
```

Étapes (mode incrémental) :

1. `uv sync` (dépendances Python)
2. `pyinstaller --noconfirm joyflow.spec` → `dist/Joyflow.exe` si `src/`,
   `assets/` ou le spec ont changé (le cache `build/` est conservé, ce qui
   accélère la ré-analyse)
3. copie de l'exe à la racine : `Joyflow.exe`
4. création du raccourci racine `Joyflow.lnk` (PowerShell/WScript)

Le mode `full` supprime `build/` et `dist/`, puis lance
`pyinstaller --clean`. À utiliser si un build incrémental donne un exe suspect.

L'exe est **one-file** : il embarque Python, la fenêtre CustomTkinter, les
ressources par défaut et l'icône. Au premier lancement, il utilise
`<racine>/data` (donc les mêmes profils que la version dev) et copie `afirst`
depuis ses ressources si le dossier est vide.

## Structure après build

```text
Joyflow.exe          # exécutable final (gitignored)
Joyflow.lnk          # raccourci (gitignored)
data/                # partagé dev + exe
dist/Joyflow.exe     # sortie PyInstaller
build/               # artefacts intermédiaires (gitignored)
```

Le dossier `dist/` peut être supprimé ; seule la racine compte. Si tu distribues
l'exe sur une autre machine, copie aussi `data/` ou laisse-le se recréer.

## Icône

`scripts/make_icon.py` génère :

- `assets/icon.png` (branding)
- `assets/icon.ico` (exe, fenêtre, raccourci)

Le script est déterministe (Pillow). Relance-le après une modification, puis
reconstruis.

## Spécificités du bundle

- Le spec inclut les hooks `pynput` et `tkinter`.
- La fenêtre de contrôle et les overlays utilisent Tk : rien de plus à
  installer (pas de WebView2, pas de navigateur).
- Pas de signature de code : SmartScreen peut afficher un avertissement.
  « Informations complémentaires » → « Exécuter quand même » pour un build
  personnel.

## Données et mises à jour

- Les profils ne sont jamais écrasés par un nouveau build ; seuls les fichiers
  manquants sont recréés depuis les ressources.
- `settings.toml` est conservé.
- `joyflow.db` est conservé ; le schéma actuel est créé automatiquement.
- Pour repartir de zéro : ferme l'app, supprime `data/joyflow.db*`.

## Vérification post-build

```powershell
.\Joyflow.exe --headless --no-hotkeys --no-overlay
```

Le processus doit rester actif avec la manette branchée ; le journal
`data/logs/joyflow.log` montre le démarrage du contrôleur. L'exe est compilé
sans console : les messages `--version` ne s'affichent pas dans un terminal.
Les builds sans console n'ont pas de `sys.stdout`/`sys.stderr` ;
`joyflow.logging_setup.ensure_standard_streams()` les redirige vers
`os.devnull`. Ferme ensuite l'instance de test (`taskkill /PID <pid> /T /F`)
et vérifie que `data/joyflow.lock` a bien été libéré au redémarrage.
