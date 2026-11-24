# Déploiement

## Commande

```powershell
.\deploy.bat
```

Par défaut le build est **incrémental** : chaque étape est sautée si ses
entrées sont plus anciennes que sa sortie (comparaison de dates via
`scripts/uptodate.ps1`). Si rien n'a changé, le build complet prend ~2 s.

```powershell
.\deploy.bat       # incrémental : reconstruit seulement ce qui a changé
.\deploy.bat full  # force tout : build frontend + PyInstaller avec cache nettoyé
```

Étapes (mode incrémental) :

1. `uv sync` (dépendances Python)
2. `pnpm install` si nécessaire
3. `pnpm build` (UI → `frontend/dist`) si `frontend/src` a changé
4. `pyinstaller --noconfirm joyflow.spec` → `dist/Joyflow.exe` si `src/`,
   `assets/`, `frontend/dist` ou le spec ont changé (le cache `build/` est
   conservé, ce qui accélère la ré-analyse)
5. copie de l'exe à la racine : `Joyflow.exe`
6. création du raccourci racine `Joyflow.lnk` (PowerShell/WScript)

Le mode `full` reproduit l'ancien comportement : build frontend forcé,
suppression de `build/` et `dist/`, puis `pyinstaller --clean`. À utiliser si
un build incrémental donne un exe suspect.

L'exe est **one-file** : il embarque Python, l'UI compilée, les ressources
par défaut et l'icône. Au premier lancement, il utilise `<racine>/data` (donc
les mêmes profils que la version dev) et copie `afirst` depuis ses ressources
si le dossier est vide.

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

- `assets/icon.png` (fenêtre, branding)
- `assets/icon.ico` (exe + raccourci)
- `frontend/public/icon.png` (favicon, copié dans `dist`)

Le script est déterministe (Pillow). Relance-le après une modification, puis
reconstruis.

## Spécificités Pywebview

- Windows 11 possède WebView2 ; sinon installe le runtime Evergreen.
- Le spec inclut les hooks `webview`, `pythonnet`, `clr_loader`, `pynput` et
  `uvicorn`.
- En cas d'échec de la fenêtre, le mode de secours CustomTkinter propose
  l'ouverture dans le navigateur : l'API reste utilisable.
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
.\Joyflow.exe --headless --port 8804 --no-hotkeys
curl http://127.0.0.1:8804/api/health
```

L'exe est compilé sans console : les messages `--version` ne s'affichent pas
dans un terminal. Utilise le journal `data/logs/joyflow.log` et l'API pour
diagnostiquer. Les builds sans console n'ont pas de `sys.stdout`/`sys.stderr` ;
`joyflow.logging_setup.ensure_standard_streams()` les redirige vers
`os.devnull` pour qu'uvicorn puisse démarrer. Ferme ensuite l'instance de test
(Ctrl+C si console, ou `taskkill /PID <pid> /T /F`). Si l'UI est blanche, ouvre
le log et vérifie le chemin `frontend` dans le bundle.
