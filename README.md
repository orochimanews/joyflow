# Joyflow

Contrôle ton ordinateur avec une manette : curseur, clics, glisser-déposer,
molette, clavier, volume et modes, le tout configurable dans des fichiers TOML.
Interface locale dans une fenêtre de bureau (Pywebview) et API locale FastAPI.

## Fonctionnalités

- Bouton **Joy ON/OFF** global (UI, manette ou raccourci `Ctrl+Alt+J`).
- Curseur analogique avec vitesse, courbe, zone morte, lissage, inversion et
  ratio largeur / hauteur (écran plus large que haut).
- Clics gauche/milieu/droit, double-clic, glisser-déposer.
- Molette analogique ou par crans, clavier/raccourcis, volume et médias.
- Modes (bureau, défilement, média) et actions globales.
- Profils complets dans `data/<profil>/`, copiables et rechargeables à chaud.
- Mapping manette générique (index bruts SDL2) avec page de test en direct.
- Journal et statistiques dans SQLite.
- Thème sombre/clair, taille de police, raccourcis d'onglets façon Chrome.

## Prérequis

- Windows 11 (testé), clavier AZERTY sans importance.
- [uv](https://docs.astral.sh/uv/) et Python 3.11+ (uv gère le venv).
- [Node.js](https://nodejs.org/) + [pnpm](https://pnpm.io/).
- WebView2 (installé par défaut sur Windows 11).
- Une manette XInput ou DirectInput (Xbox One validée).

## Installation

```powershell
uv sync
pnpm install --dir frontend
```

Copie `.env.example` vers `.env` si nécessaire (déjà créé dans ce dépôt). Le
port et le niveau de logs s'y règlent.

## Lancer

```powershell
.\dev.bat
```

ou manuellement :

```powershell
pnpm --dir frontend dev          # terminal 1 : Vite (127.0.0.1:5173)
uv run python -m joyflow --dev   # terminal 2 : fenêtre + API (8765)
```

Sans mode dev (utilise `frontend/dist` déjà construit) :

```powershell
pnpm --dir frontend build
uv run python -m joyflow
```

Options utiles :

```powershell
uv run python -m joyflow --headless          # API seule (tests agent)
uv run python -m joyflow --port 8799         # autre port
uv run python -m joyflow --no-hotkeys        # ne pas capturer le raccourci global
```

Si une instance Joyflow tourne déjà sur le port, le lancement s'arrête avec un
message clair : ferme l'instance ou choisis un autre port.

## Utilisation

- **Accueil** : état Joy, manette, profil et mode ; boutons de mode.
- **Manette** : nom du périphérique, valeurs brutes des boutons/axes et mapping.
- **Actions** : lecture des liaisons du profil, erreurs de configuration.
- **Commandes** : catalogue complet avec paramètres et exemples.
- **Profils** : activer, créer depuis un autre profil, ouvrir le dossier,
  supprimer (sauf `afirst` et le profil actif).
- **Journal** : événements et erreurs, horodatage local.
- **Paramètres** : thème, taille de police, Joy au démarrage, raccourci global.

Après modification d'un `.toml`, clique **Recharger** sur la page Actions ou
Manette (le fichier n'est pas surveillé automatiquement).

Raccourcis : `Ctrl+1` à `Ctrl+7` pour les onglets, `Ctrl+9` pour Paramètres,
`Échap` ferme les fenêtres ou retire le focus d'un champ.

## Données et configuration

```text
data/
  settings.toml        # préférences de l'application (réécrit par l'UI)
  joyflow.db           # journal + statistiques (SQLite, ignoré par git)
  logs/joyflow.log     # logs rotatifs
  afirst/
    profile.toml       # modes du profil
    actions/
      main.toml        # liaisons manette -> commandes
      autres.toml      # optionnel : autres fichiers d'actions
    gamepad.toml       # mapping des index bruts
```

Le nom du dossier est le nom du profil. Les fichiers de profil ne sont jamais
réécrits par l'application : tu gardes tes commentaires et ton organisation.

Les actions sont définies dans les fichiers `*.toml` du sous-dossier
`actions/` (un ou plusieurs `[[action]]` par fichier, noms libres,
`main.toml` lu comme les autres, tous chargés par ordre de nom). Un nom
d'action dupliqué entre deux fichiers est ignoré avec une erreur.

Les préférences de l'application sont dans `data/settings.toml` (thème, police,
profil actif, Joy au démarrage, raccourci global, vitesse et ratio X/Y du
curseur, carré de mode). Ce fichier est réécrit quand tu cliques
**Enregistrer** dans les paramètres.

Exemple d'action :

```toml
[[action]]
name = "click_left"
mode = "normal"
button = "a"
commands = ['click(button="left")']

[[action]]
name = "cursor_move"
mode = "normal"
button = "left_stick"
trigger = "analog"
commands = ['move(speed=1150, curve=1.7)']
```

`button` est facultatif : `button = ""` (ou la clé absente) conserve l'action
sans liaison manette. Elle apparaît dans la page **Actions** (« Non liée »)
mais ne se déclenche pas.

Références : [commands.md](commands.md) et [joypad.md](joypad.md).

## Profil `afirst` fourni

| Mode | Manette |
|---|---|
| `normal` | Stick gauche = curseur, stick droit = molette (personnalisable), A/B/X = clics, Y = drag, LB/RB = molette par crans, croix = flèches |
| `grid` | Grille 3x3 (L3) : le stick (gauche ou droit, au choix dans `profile.toml`) place le curseur au centre d'une case puis le mode se referme, sans clic |
| global | Guide = Joy ON/OFF |

## Tests et qualité

```powershell
uv run ruff check src tests
uv run pytest
pnpm --dir frontend build
```

Les tests utilisent un dossier `data/` temporaire et des backends manette/souris
simulés : aucun clic réel n'est envoyé par la suite de tests.

Pour vérifier les index bruts d'une manette réelle :

```powershell
uv run python scripts/gamepad_probe.py --seconds 20
```

Appuie sur chaque bouton et note les index affichés, puis reporte-les dans
`gamepad.toml`.

## Construire l'exécutable

```powershell
.\deploy.bat
```

Le script installe les dépendances, construit l'UI, produit `dist\Joyflow.exe`,
le copie à la racine sous `Joyflow.exe` et crée `Joyflow.lnk`. L'exe utilise le
dossier `data/` de la racine : dev et version packagée partagent les mêmes
profils, réglages et base.

Détails : [docs/deployment.md](docs/deployment.md).

## Sécurité et limites

- Joyflow injecte des entrées souris/clavier locales. Les actions `open`,
  `key` et `text` sont puissantes : ne charge que des profils de confiance.
- Une seule manette est pilotée à la fois ; le choix se fait dans
  `gamepad.toml` ou sur la page Manette (via l'index).
- Pas de tray, d'overlay, de profils par application ni de macros enregistrées
  pour l'instant. Voir [docs/bugs.md](docs/bugs.md).

## Dépannage

| Problème | Piste |
|---|---|
| Port occupé | Ferme l'instance, ou `--port 8799` / `JOYFLOW_PORT=8799` |
| Manette non détectée | Rebranche, attends 2 s, ouvre la page Manette, vérifie `[device]` |
| Mauvais bouton | Relève l'index brut sur la page Manette et corrige `gamepad.toml` |
| Gâchettes inversées | Ajuste `triggers.raw_min` (`-1.0` ou `0.0`) |
| Fenêtre intégrée KO | Un mode de secours propose d'ouvrir l'UI dans le navigateur |
| Raccourci global inactif | Conflit avec un autre logiciel ; change le raccourci |
| Comportement inattendu | `data/joyflow.db` (page Journal) et `data/logs/joyflow.log` |

## Licence

Projet personnel. Aucune licence explicite pour l'instant.
