# Joyflow

Contrôle ton ordinateur avec une manette : curseur, clics, glisser-déposer,
molette, clavier, volume et modes, le tout configurable dans des fichiers TOML.
Petite fenêtre de contrôle native (CustomTkinter), sans serveur web.

## Fonctionnalités

- Bouton **Joy ON/OFF** global (fenêtre, manette ou raccourci `Ctrl+Alt+J`).
- Curseur analogique avec vitesse, courbe, zone morte, lissage, inversion et
  ratio largeur / hauteur (écran plus large que haut).
- Clics gauche/milieu/droit, double-clic, glisser-déposer.
- Molette analogique ou par crans, clavier/raccourcis, volume et médias.
- Modes (bureau, défilement, média) et actions globales.
- Profils complets dans `data/<profil>/`, copiables et rechargeables à chaud
  (commande `refresh()`).
- Mapping manette générique (index bruts SDL2).
- Carré de mode en overlay, sélecteur de macros, clavier virtuel cliquable.
- Journal et statistiques dans SQLite.

## Prérequis

- Windows 11 (testé), clavier AZERTY sans importance.
- [uv](https://docs.astral.sh/uv/) et Python 3.11+ (uv gère le venv).
- Une manette XInput ou DirectInput (Xbox One validée).

## Installation

```powershell
uv sync
```

Copie `.env.example` vers `.env` si nécessaire (déjà créé dans ce dépôt). Le
niveau de logs et le dossier de données s'y règlent.

## Lancer

```powershell
.\dev.bat
```

ou manuellement :

```powershell
uv run python -m joyflow
```

Options utiles :

```powershell
uv run python -m joyflow --headless      # moteur seul, sans fenêtre
uv run python -m joyflow --no-hotkeys    # ne pas capturer le raccourci global
uv run python -m joyflow --no-overlay    # masquer le carré de mode
```

Si une instance Joyflow tourne déjà (verrou `data/joyflow.lock`), le lancement
s'arrête avec un message clair : ferme l'instance existante.

## Utilisation

La fenêtre de contrôle est volontairement minimale :

- **Contrôle Joy** : commutateur ON/OFF (comme le raccourci global).
- **Mode** : mode courant du profil actif.
- **Manette** : nom du périphérique détecté (vert = connectée).
- Avertissements/erreurs du profil actif, et bouton **Quitter**.

Tous les réglages vivent dans les TOML de `data/` : édite le fichier pendant
que l'app tourne puis lance la commande `refresh()` (liée à une manette ou
au raccourci global), ou redémarre. Le profil actif se change via la commande
`profile()` ou `data/settings.toml` (`app.profile`).

## Données et configuration

```text
data/
  settings.toml        # préférences de l'application
  joyflow.lock         # verrou mono-instance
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

Les préférences de l'application sont dans `data/settings.toml` (thème et
police de la fenêtre, profil actif, Joy au démarrage, raccourci global,
vitesse et ratio X/Y du curseur, carré de mode, sélecteur de macros).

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
sans liaison manette. Elle reste chargée mais ne se déclenche pas.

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

Le script installe les dépendances, produit `dist\Joyflow.exe`, le copie à la
racine sous `Joyflow.exe` et crée `Joyflow.lnk`. L'exe utilise le dossier
`data/` de la racine : dev et version packagée partagent les mêmes profils,
réglages et base.

Détails : [docs/deployment.md](docs/deployment.md).

## Sécurité et limites

- Joyflow injecte des entrées souris/clavier locales. Les actions `open`,
  `key` et `text` sont puissantes : ne charge que des profils de confiance.
- Une seule manette est pilotée à la fois ; le choix se fait dans
  `gamepad.toml`.
- Pas de tray, d'overlay in-game, de profils par application ni de macros
  enregistrées pour l'instant. Voir [docs/bugs.md](docs/bugs.md).

## Dépannage

| Problème | Piste |
|---|---|
| « instance déjà en cours » | Ferme l'instance existante (verrou `data/joyflow.lock`) |
| Manette non détectée | Rebranche, attends 2 s, vérifie `[device]` de `gamepad.toml` |
| Mauvais bouton | Relève l'index brut (`scripts/gamepad_probe.py`) et corrige `gamepad.toml` |
| Gâchettes inversées | Ajuste `triggers.raw_min` (`-1.0` ou `0.0`) |
| Raccourci global inactif | Conflit avec un autre logiciel ; change `[hotkeys]` dans `settings.toml` |
| Comportement inattendu | `data/joyflow.db` et `data/logs/joyflow.log` |

## Licence

Projet personnel. Aucune licence explicite pour l'instant.
