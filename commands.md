# Commandes Joyflow

Les commandes sont écrites dans un fichier `*.toml` du sous-dossier
`data/<profil>/actions/` (par exemple `main.toml`), dans le tableau
`commands` d'une action. Une action peut enchaîner plusieurs commandes :

```toml
[[action]]
name = "double_click_drag"
mode = "normal"
button = "b"
commands = [
  'click(button="left", count=2)',
  "sleep(ms=120)",
  "drag()",
]
```

Le champ `button` est **facultatif** : laisse-le vide (`button = ""`) ou omets
la clé pour garder une action sans liaison manette. Elle reste visible dans la
page **Actions** (étiquette « Non liée ») mais n'est jamais déclenchée par la
manette : utile pour préparer une action ou conserver une chaîne de commandes
en attendant de lui choisir un bouton. `commands` reste obligatoire.

## Syntaxe

```text
nom
nom(param=valeur, autre=valeur)
```

- Les chaînes de caractères entre guillemets : `"mon texte"`.
- Les nombres : `100`, `1.5`, `-3`.
- Les booléens : `true` / `false`.
- En TOML, utilise des chaînes littérales `'...'` pour éviter d'échapper les
  guillemets internes.
- Les paramètres inconnus, les types incorrects et les valeurs hors bornes
  sont refusés et affichés dans la page **Actions**.
- Sans paramètre, la valeur par défaut s'applique.

## Commandes souris

### `click`

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `button` | `left`, `middle`, `right` | `left` | Bouton cliqué |
| `count` | entier 1..5 | `1` | Nombre de clics |
| `interval` | entier 0..500 | `60` | Délai entre deux clics (ms) |

Exemples : `click()`, `click(button="right")`, `click(button="left", count=2)`

### `down` / `up`

Maintient ou relâche un bouton (utile pour les chaînes personnalisées).

| Paramètre | Type | Défaut |
|---|---|---|
| `button` | `left`, `middle`, `right` | `left` |

### `drag`

Bascule le glisser-déposer : premier appel = bouton gauche enfoncé, deuxième
appel = relâché. L'état est affiché sur le tableau de bord.

Exemple : `drag()`

## Curseur et molette

### `move`

Commande **analogique** : elle utilise en continu la position du stick ou de la
gâchette liée à l'action (`button = "left_stick"`, `"right_stick"`, `"lt"` ou
`"rt"`). Elle ne peut pas être utilisée sur un bouton numérique.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `speed` | nombre 100..6000 | `1150` | Vitesse maximale en pixels/seconde |
| `curve` | nombre 0.5..4 | `1.7` | Courbe de réponse (2 = plus précis près du centre) |
| `deadzone` | nombre 0..0.6 | `0.16` | Zone morte radiale du stick |
| `accel` | nombre 0..1 | `0.08` | Lissage (0 = instantané, 1 = très progressif) |
| `vertical_scale` | nombre 0.2..2 | `1` | Multiplicateur vertical |
| `invert_x` | booléen | `false` | Inverse l'axe horizontal |
| `invert_y` | booléen | `false` | Inverse l'axe vertical |

Exemples :

```toml
# Curseur rapide
commands = ['move(speed=1600, curve=1.5)']

# Curseur lent et précis pour le dessin
commands = ['move(speed=450, curve=2.2, deadzone=0.2, accel=0.2)']
```

Le réglage global `cursor.x_ratio` de `data/settings.toml` (page Paramètres,
« Ratio largeur / hauteur ») multiplie lui aussi l'axe horizontal, en plus des
paramètres ci-dessus : sur un écran plus large que haut, `x_ratio = 1.5` fait
parcourir 1,5× plus de distance en largeur qu'en hauteur. Il ne s'applique
qu'à `move()` : ni `scroll()`, ni la grille 3x3, ni les déplacements absolus ne
sont modifiés. `vertical_scale` reste disponible pour ajuster la hauteur d'une
action précise.

### `scroll`

Commande **analogique** : fait défiler avec l'axe vertical du stick ou une
gâchette. Pousser le stick vers le haut fait défiler vers le haut.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `amount` | nombre 1..200 | `9` | Crans de molette par seconde à pleine inclinaison |
| `curve` | nombre 0.5..4 | `1.8` | Courbe de réponse |
| `deadzone` | nombre 0..0.6 | `0.18` | Zone morte radiale |
| `invert` | booléen | `false` | Inverse le sens |

### `stick_arrows`

Commande **analogique** : l'axe horizontal du stick répète la flèche gauche
ou droite tant que le stick est incliné. Une pression part immédiatement dès
le seuil, puis la flèche est tapée `rate` fois par seconde à pleine
inclinaison (moins si l'inclinaison est plus faible). Pratique pour avancer
dans une vidéo YouTube : chaque pression de flèche avance d'environ 5 s.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `rate` | nombre 1..60 | `6` | Pressions de flèche par seconde à pleine inclinaison |
| `deadzone` | nombre 0..0.6 | `0.18` | Zone morte radiale |
| `invert` | booléen | `false` | Inverse gauche et droite |

La direction est prise au-delà de 50 % d'inclinaison et abandonnée sous 35 %
ou quand le stick passe de l'autre côté. L'axe vertical du stick est ignoré :
on peut combiner cette commande avec `scroll()` sur le même stick pour garder
le défilement vertical.

Exemple : `stick_arrows(deadzone=0.2, rate=6)`

### `scroll_steps`

Défilement fixe, utilisable sur un bouton.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `amount` | entier -20..20 | `3` | Crans, positif = haut |

Exemple : `scroll_steps(amount=-3)`

### `jump`

Place le curseur à des **coordonnées absolues** de l'écran : saut instantané,
aucun glissement intermédiaire (contrairement à `move()`, la commande n'est pas
analogique et se déclenche sur un bouton). Les coordonnées sont exprimées en
pixels depuis le coin haut-gauche de l'écran primaire ; des coordonnées
négatives visent un écran secondaire placé à gauche ou au-dessus de l'écran
principal. Pratique pour viser un bouton d'interface toujours au même endroit
(plein écran, fenêtre maximisée).

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `x` | entier **requis** -32768..32768 | — | Coordonnée horizontale en pixels (0 = bord gauche) |
| `y` | entier **requis** -32768..32768 | — | Coordonnée verticale en pixels (0 = bord haut) |

Exemples :

```toml
# Centre d'un écran 1920x1080
commands = ["jump(x=960, y=540)", 'click(button="left")']

# Écran secondaire à gauche du principal
commands = ["jump(x=-960, y=540)"]
```

La vitesse du curseur (`cursor.speed`) et le ratio X/Y (`cursor.x_ratio`) de
`data/settings.toml` ne s'appliquent pas à `jump()` : le saut est direct.

### `tobii`

Déplace le curseur à l'endroit regardé via **Tobii Eye Tracker** (`tobii_stream_engine.dll`).
Les paramètres par défaut et les décalages de calibration (`offset_x`, `offset_y`)
se règlent dans la section `[tobii]` de `data/settings.toml`.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `timeout` | entier 20..2000 | `settings.toml` (`200`) | Délai maximal d'attente en ms |
| `clamp` | booléen | `settings.toml` (`true`) | Limite les coordonnées à l'écran |

Exemples : `tobii()`, `tobii(timeout=300)`

### `tobii_coords`

Récupère les coordonnées du regard Tobii (pixels et normalisées) **sans déplacer
le curseur**, les mémorise pour exploitation ultérieure et les journalise.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `timeout` | entier 20..2000 | `settings.toml` (`200`) | Délai maximal d'attente en ms |
| `clamp` | booléen | `settings.toml` (`true`) | Limite les coordonnées à l'écran |
| `log` | booléen | `true` | Journalise les coordonnées récupérées |

Exemples : `tobii_coords()`, `tobii_coords(log=false)`

## Clavier

### `key`

Appuie sur une touche ou un raccourci. Les touches sont séparées par `+`.

| Paramètre | Type | Défaut |
|---|---|---|
| `keys` | chaîne **requise** | — |

Noms courants : `ctrl`, `alt`, `shift`, `win`, `enter`, `esc`, `tab`, `space`,
`backspace`, `delete`, `home`, `end`, `page_up`, `page_down`, flèches (`up`,
`down`, `left`, `right`), `f1` à `f20`, `browser_back`, `browser_forward`,
`media_play_pause`, `media_next`, `media_previous`, `media_volume_up`,
`media_volume_down`, `media_volume_mute`.

Exemples : `key(keys="ctrl+c")`, `key(keys="alt+Left")`, `key(keys="esc")`

### `text`

Tape un texte dans la fenêtre active.

| Paramètre | Type | Défaut |
|---|---|---|
| `value` | chaîne **requise** | — |

Exemple : `text(value="Bonjour")`

### `erase_word`

Efface le **dernier mot** avant le curseur, comme `Ctrl+Retour arrière` sous
Windows. La commande passe par le raccourci clavier de la fenêtre active : les
applications qui gèrent autrement la suppression de mot gardent leur propre
comportement.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `count` | entier 1..20 | `1` | Nombre de mots à effacer |

Exemples : `erase_word()`, `erase_word(count=3)`

### `write`

Écrit un élément d'une **liste cyclique** : le premier appui écrit le premier
élément et le **sélectionne** ; rappuyer sur la même touche efface
l'élément sélectionné et écrit le suivant (après le dernier, retour au
premier) ; appuyer sur **n'importe quelle autre touche** valide l'élément
sélectionné — la prochaine pression repart alors du premier élément.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `value` | chaîne **requise** | — | Éléments (lettres ou mots) séparés par `sep` |
| `sep` | chaîne | `" "` (espace) | Séparateur entre les éléments |

L'effacement utilise autant de ⌫ (retour arrière) que de caractères tapés :
mots et accents sont remplacés proprement. Chaque action garde son propre
cycle ; changer de mode ou de profil, désactiver Joy ou arrêter l'application
réinitialisent la sélection. Combinée au mode `keyboard()` ou à un mode
toggle dédié, elle permet d'écrire sans clavier virtuel.

Exemples :

```toml
[[action]]
name = "lettres_abcd"
label = "a b c d"
mode = "write"
button = "rb"
commands = ['write(value="a b c d")']

# Des mots entiers, séparés par des virgules
commands = ['write(value="oui, non, peut-être", sep=",")']
```

Voir le mode `write` du profil `afirst` (`actions/write.toml`) pour un
exemple complet : entrée/sortie sur Back, cycles de lettres sur les boutons,
espace / retour arrière / entrée sur le pad.

### `keyboard`

Affiche ou masque le **clavier virtuel** : un panneau toujours au premier plan
dont on clique les touches avec le curseur. Chaque touche tapée écrit son
caractère dans la fenêtre active — le panneau ne prend jamais le focus
(`WS_EX_NOACTIVATE`), le curseur texte reste où il est et la saisie arrive au
bon endroit.

Le clavier **reste ouvert** jusqu'à fermeture explicite : touche ✕ du panneau
(agrandie), ou nouvel appel de la commande (bascule). Contrairement au
sélecteur de macros, cliquer une touche ne le referme jamais. La touche ⇧
majuscule vaut pour le caractère suivant (relâchement automatique) ; la
touche **@** (Sym) juste après fonctionne pareil mais affiche une couche de
**symboles** sur toutes les touches des rangées du haut — ² ³ € @ { } [ ]
< > | \ ~ $ % ù £ « » … etc., des caractères absents des disposition de base.
Les deux couches sont exclusives et se désarment après une touche.

La **rangée spéciale** sous les lettres porte Échap, Maj, Sym, l'espace,
Retour ⌫, Suppr et Entrée ↵ ; Échap et Suppr ne sont pas des caractères et
passent par le canal hotkey (`hotkey:esc|del`).

Une rangée de **raccourcis utiles** complète les lettres, cliquable comme les
autres touches. Elle est entièrement définie par **`data/keyboard.toml`** :
au premier affichage, le fichier est créé avec les raccourcis par défaut —
`Copier`/`Couper`/`Coller` (Ctrl+C/X/V), `Sél. tout` (Ctrl+A), `Annuler`
(Ctrl+Z), `Rétablir` (Ctrl+Y), `Ligne` (sélectionner la ligne entière : Début
puis Maj+Fin), `Tab`, `Début`, `Fin`, les flèches `← ↑ ↓ →`, `Échap`,
`Alt+Tab`, `Alt+F4`, `Bureau` (Win+D), `F5`, `Chercher` (Win+S), `⏯`/`⏮`/`⏭`
(pause/play et pistes), `Muet`, `Vol +`/`Vol -`, `Zoom +`/`Zoom -`/`Zoom 100`
et `Verrou` (Win+L).

### Raccourcis du clavier (`data/keyboard.toml`)

Le fichier t'appartient : l'application le lit à chaque ouverture du clavier
et ne le réécrit jamais. Chaque bloc `[[keys]]` y est une touche, affichée
dans l'ordre du fichier ; réordonne, supprime ou ajoute librement, puis
rouvre le clavier (pas besoin de redémarrer). Trois styles : `hotkey`
(combinaison pynput, tokens séparés par `+`, raccourcis successifs séparés
par des virgules), `commands` (commande(s) du DSL — le même que les actions
et les macros, exécutées comme une chaîne sur l'exécuteur) ou `text`
(texte tapé tel quel — priorité : `hotkey` puis `commands` puis `text`) :

```toml
[[keys]]
label = "Sél. tout"
hotkey = "ctrl+a"

[[keys]]
label = "Muet"
commands = 'volume(action="mute")'

[[keys]]
label = "Clic lent"
commands = ['down(button="left")', 'sleep(ms=150)', 'up(button="left")']

[[keys]]
label = "Mail"
text = "moi@exemple.fr"
```

Une commande invalide (inconnue, paramètre faux, commande analogique
`move`/`scroll`/`stick_arrows` réservée au stick) est ignorée et signalée
dans le journal, comme les autres entrées fautives.

`new_row = true` commence une nouvelle rangée de touches avant celle-ci
(comme dans `macros.toml`). Jusqu'à 30 touches et 4 rangées (le panneau
grandit tout seul, une rangée de plus tous les 10). Résistance aux erreurs :
une entrée invalide est ignorée et signalée dans le journal sans casser les
autres ; si le fichier devient illisible, les raccourcis par défaut
reprennent.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `value` | `toggle`, `on`, `off` | `toggle` | Basculer, afficher ou masquer |
| `layout` | `azerty`, `qwerty` | `azerty` | Disposition des touches |
| `scale` | nombre 0.5..2.0 | `1` | Taille (1 = grand, facile à viser) |
| `position` | `center`, `bottom`, `top`, `left`, `right` | `center` | Placement à l'écran |

Rappuyer sur le bouton lié referme le panneau. Les options s'appliquent à
l'ouverture : rappeler la commande avec d'autres options pendant qu'il est
affiché reconstruit le panneau. Nécessite la fenêtre Joyflow : en mode
`--headless` la commande journalise un avertissement et ne bloque jamais.

Exemples :

```toml
[[action]]
name = "clavier"
mode = "*"
button = "r3"
commands = ['keyboard(value="toggle")']

# Grand clavier en bas de l'écran, disposition QWERTY
commands = ['keyboard(value="on", layout="qwerty", scale=1.4, position="bottom")']
```

### `words`

Affiche ou masque le **panneau de mots** : des blocs de mots ou de phrases
stockés dans **`data/words.toml`**, éditables directement dans le panneau.

Chaque bloc est un **input** : clique un bloc pour le sélectionner, tape dans
son input pour corriger ou inventer un mot (Entrée ou clic ailleurs
enregistre dans `words.toml`). À droite de chaque champ, l'icône **⧉** copie
le texte du champ dans le presse-papiers (le bloc flashe et le titre affiche
« Copié ✓ ») — le texte copié est celui du champ, même non encore enregistré.

Pour **supprimer** un mot, vide son champ : il disparaît à
l'enregistrement. Le bloc en pointillés **+ Ajouter** ajoute un nouveau mot.
Un mot marqué `new_row = true` dans le fichier commence une nouvelle rangée
de blocs. Le nombre de colonnes, la taille des blocs, la police et le
placement se règlent dans la section `[words]` de `data/settings.toml` (avec
`enabled = false` pour couper la commande).

Le panneau **reste ouvert** jusqu'au ✕ ou à Échap — les copies se répètent.
Le fichier est relu à chaque ouverture : c'est lui la référence, les
éditions à la main s'appliquent en rouvrant le panneau (pas besoin de
redémarrer). Si le fichier devient illisible, les mots par défaut reprennent
et l'erreur est signalée dans le journal.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `value` | `toggle`, `on`, `off` | `toggle` | Basculer, afficher ou masquer |
| `position` | `center`, `bottom`, `top`, `left`, `right` | `settings.toml` | Placement à l'écran |

Nécessite la fenêtre Joyflow : en mode `--headless` la commande journalise un
avertissement et ne bloque jamais.

Exemple :

```toml
[[action]]
name = "mots"
mode = "*"
button = "lb"
commands = ['words(value="toggle")']
```

## Enchaînement

### `sleep`

Pause la chaîne de commandes (exécutée dans un thread dédié, sans bloquer la
lecture de la manette).

| Paramètre | Type | Défaut |
|---|---|---|
| `ms` | entier 0..5000 | `100` |

## Contrôle Joyflow

### `mode`

Active un mode déclaré dans `profile.toml`.

| Paramètre | Type | Défaut |
|---|---|---|
| `name` | chaîne **requise** | — |

Exemple : `mode(name="grid")`

### `mode_pick`

Arme la **sélection de mode** : après l'appui qui déclenche la commande, la
prochaine flèche du pad active le mode associé (one-shot). Chaque flèche non
configurée (vide) et tout autre appui **annulent** la sélection — l'appui qui
choisit (ou annule) est toujours consommé, il ne déclenche pas les actions du
mode courant.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `up` | chaîne | `""` | Mode activé par la flèche haut (vide = annule) |
| `down` | chaîne | `""` | Mode activé par la flèche bas (vide = annule) |
| `left` | chaîne | `""` | Mode activé par la flèche gauche (vide = annule) |
| `right` | chaîne | `""` | Mode activé par la flèche droite (vide = annule) |
| `timeout` | entier 0..10000 | `2000` | Délai d'attente du choix en ms (0 = illimité) |

Si deux flèches sont pressées en même temps, l'ordre haut → bas → gauche →
droite départage. Les modes inconnus sont ignorés avec un avertissement dans
le journal ; si aucune flèche ne pointe vers un mode existant, la chaîne
échoue (comme un `mode()` inconnu). Une désactivation de Joy, un changement de
profil ou un `mode()` explicite désarment la sélection.

Exemple :

```toml
[[action]]
name = "mode_menu"
mode = "*"
button = "back"
commands = ['mode_pick(up="grid", down="normal")']
```

### `grid`

Arme la **grille 3x3** sans changer de mode : le curseur va au centre de
l'écran, puis la prochaine inclinaison franche du stick choisi place le
curseur au centre de la case visée (la commande se désarme après le choix).
Un rappui sur le bouton qui a armé la grille (ou n'importe quel autre appui
frais), le délai d'expiration, la désactivation de Joy ou un changement de
mode/profil **annulent** la sélection ; l'appui qui annule est consommé, il
ne déclenche pas les actions du mode courant. Le mode doit rester incliné
près du centre avant l'inclinaison de sélection (pas de choix instantané si
le stick était déjà incliné à l'armement).

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `stick` | `left` ou `right` | `left` | Stick qui choisit la case |
| `threshold` | nombre 0.05..1.0 | `0.5` | Inclinaison qui valide une case |
| `timeout` | entier 0..10000 | `2000` | Délai d'annulation en ms (0 = illimité) |

Exemple :

```toml
[[action]]
name = "grid_pick"
mode = "normal"
button = "lb"
commands = ["grid()"]
```

## Macros
Les macros sont des actions spéciales stockées dans des blocs `[[macro]]`.
Elles peuvent vivre dans `macros.toml` à la racine du profil, **ou dans
n'importe quel fichier `actions/*.toml`** (reconnues au bloc `[[macro]]`, même
fichier que les actions). Chaque macro porte un nom et
enchaîne une ou plusieurs commandes :

```toml
[[macro]]
name = "capture"
label = "Capture d'écran"
commands = ['key(keys="win+shift+s")']

[[macro]]
name = "netflix"
commands = ['open(target="https://netflix.com")', 'sleep(ms=800)', 'key(keys="f")']
```

Si une macro est définie deux fois (par exemple dans `macros.toml` et dans un
fichier d'actions), la première trouvée gagne (`macros.toml` d'abord, puis les
fichiers `actions/` par ordre alphabétique) et le doublon est signalé.

| Clé | Valeurs | Défaut | Effet |
|---|---|---|---|
| `name` | chaîne, unique, requise | — | Identifiant utilisé par `macro(name=...)` |
| `label` | chaîne | `name` | Texte affiché sur le bloc du sélecteur |
| `commands` | liste **requise** | — | Chaîne de commandes, comme une action (pas de `move`/`scroll`) |
| `enabled` | booléen | `true` | `false` : la macro est ignorée |
| `new_row` | booléen | `false` | `true` : le sélecteur commence une nouvelle ligne de blocs avant cette macro |

Les erreurs (commande inconnue, doublon, liste vide) sont signalées dans la
page **Actions** sans bloquer les autres macros.

### `macro`

Lance une macro stockée, ou ouvre le **sélecteur de macros**.

| Paramètre | Type | Défaut |
|---|---|---|
| `name` | chaîne | — |

- `macro()` : le curseur va au centre de l'écran et un panneau compact s'affiche
  au-dessus de tout, avec un bloc par macro (son nom). Les blocs se placent sur
  des lignes de 10 au maximum ; écrire `new_row = true` dans un bloc `[[macro]]`
  force un retour à la ligne avant ce bloc. Cliquer un bloc referme
  le sélecteur et déclenche la macro ; Échap ou un clic hors des blocs annule.
  Rappuyer sur la touche attachée à `macro()` referme aussi le sélecteur
  (bascule ouvrir/fermer). Pour viser, garde l'action `move` active dans le
  mode courant.
- `macro(name="capture")` : déclenche directement la macro nommée, sans
  sélecteur (échoue comme un `mode()` inconnu si le nom n'existe pas).

Le sélecteur nécessite la fenêtre Joyflow : en mode `--headless` la commande
journalise un avertissement et ne bloque jamais.

Exemple :

```toml
[[action]]
name = "macro_menu"
mode = "*"
button = "r3"
commands = ["macro()"]
```

## Modes oneshot et grille

`profile.toml` accepte une table `[mode_options.<mode>]` par mode déclaré :

| Clé | Valeurs | Défaut | Effet |
|---|---|---|---|
| `behavior` | `toggle`, `oneshot` | `toggle` | `toggle` : rester dans le mode jusqu'à une nouvelle commande `mode()`. `oneshot` : le mode se referme dès qu'une nouvelle touche est pressée (rappuyer sur la touche du mode sort donc du mode). |
| `grid` | `true`, `false` | `false` | Mode **grille 3x3** : à l'activation le curseur va au centre de l'écran, et une inclinaison du stick (voir `stick`) place le curseur au centre de l'une des 9 cases invisibles puis referme le mode. **Aucun clic n'est effectué** : la grille ne fait que déplacer le curseur. |
| `stick` | `left`, `right` | `left` | Stick utilisé par la grille pour choisir une case : stick gauche (`left`, défaut) ou stick droit (`right`). |
| `threshold` | nombre 0.1..0.95 | `0.5` | Inclinaison du stick qui valide une case. La direction est lue par composante (seuil/2 par axe) : les 8 directions extérieures correspondent aux 8 cases autour du centre. |

```toml
modes = ["normal", "grid"]

[mode_options.grid]
behavior = "oneshot"
grid = true
stick = "left"   # ou "right" pour utiliser le stick droit
threshold = 0.5
```

La grille est un mode « curseur seul » : aucun clic n'est envoyé, ni à l'entrée,
ni au choix de la case, ni à la sortie. Pour cliquer, on utilise les actions du
mode `normal` une fois la grille refermée. Il est donc inutile de lier une
commande `click()` à un bouton en `mode = "grid"` : en mode `oneshot`, l'appui
referme déjà le mode. Le stick de sélection se choisit avec `stick = "left"`
(défaut) ou `stick = "right"`.

La case centrale est sélectionnée en activant simplement le mode (le curseur va
au centre) puis en en ressortant. Après une entrée le stick doit revenir proche
du centre avant de valider une case : une inclinaison maintenue pendant
l'activation ne sélectionne jamais par accident. Un flick axial vise une case
de bord (haut, bas, gauche, droite), un flick diagonal vise un coin.

### `joy`

Active, désactive ou bascule le contrôle Joy. Désactiver Joy relâche
immédiatement le glisser-déposer et les boutons maintenus.

| Paramètre | Type | Défaut |
|---|---|---|
| `value` | `toggle`, `on`, `off` | `toggle` |

### `window`

Affiche, masque ou bascule la **fenêtre de contrôle Joyflow** elle-même
(différent de `keyboard()` qui ouvre le clavier virtuel). Masquer **réduit**
la fenêtre : son icône reste visible et cliquable dans la barre des tâches,
clic dessus (ou `window(value="on")`) pour la remonter au premier plan.
Utile pour libérer l'écran à la manette : la fenêtre reste en arrière-plan, le
contrôle Joy et les raccourcis continuent de fonctionner, et la commande
`window(value="toggle")` la fait revenir. En mode `--headless`, `on`/`toggle`
journalisent un avertissement et `off` réussit toujours.

| Paramètre | Type | Défaut |
|---|---|---|
| `value` | `toggle`, `on`, `off` | `toggle` |

Exemple : `commands = ['window(value="toggle")']`

### `profile`

Charge un autre dossier de profil, relit ses TOML et enregistre ce choix dans
`settings.toml`.

| Paramètre | Type | Défaut |
|---|---|---|
| `name` | chaîne **requise** | — |

Exemple : `profile(name="gaming")`

## Système

### `open`

Ouvre une application, un fichier ou une URL avec Windows (`os.startfile`).

| Paramètre | Type | Défaut |
|---|---|---|
| `target` | chaîne **requise** | — |

Exemples : `open(target="notepad.exe")`, `open(target="https://example.com")`

### `open_console`

Ouvre une console dans le dossier actuellement affiché par la fenêtre
Explorateur de fichiers active ; si aucune fenêtre Explorateur n'est au
premier plan, la plus récente est utilisée. La console est hébergée par le
terminal par défaut de Windows (Windows Terminal sur Windows 11 s'il est
configuré comme terminal par défaut).

| Paramètre | Type | Défaut |
|---|---|---|
| `shell` | `cmd`, `powershell` | `cmd` |

Exemples : `open_console()`, `open_console(shell="powershell")`

En cas d'erreur (aucun dossier réel ouvert, par exemple « Ce PC » ou la
Corbeille), la chaîne est interrompue et l'erreur est journalisée.

### `open_root`

Affiche la **racine du site** dans l'onglet courant du navigateur au premier
plan : l'adresse lue dans la barre d'adresse est ramenée à `scheme://domaine/`
puis l'onglet affiché y navigue (`Ctrl+L`, saisie de l'adresse, `Entrée`) —
aucun nouvel onglet n'est ouvert. Par exemple, sur
`https://www.youtube.com/watch?v=x`, l'onglet courant affiche
`https://www.youtube.com/`. Fonctionne avec Chrome, Brave, Edge et Firefox.

En cas d'erreur (aucun navigateur au premier plan, adresse illisible), la
chaîne est interrompue et l'erreur est journalisée.

Exemple : `open_root()`

```toml
[[action]]
name = "racine"
label = "Racine du site"
mode = "special"
button = "b"
commands = ["open_root()"]
```

### `volume`

| Paramètre | Type | Défaut |
|---|---|---|
| `action` | `up`, `down`, `mute` | `up` |

### `media`

| Paramètre | Type | Défaut |
|---|---|---|
| `action` | `play_pause`, `next`, `previous`, `mute` | `play_pause` |

### `log`

Écrit un message dans le journal, pour diagnostiquer un profil.

| Paramètre | Type | Défaut |
|---|---|---|
| `message` | chaîne **requise** | — |

Exemple : `log(message="Mode gaming actif")`

### `refresh`

Recharge le profil actif depuis `data/` (actions, modes, macros) et réapplique
les réglages (vitesse du curseur, raccourci Joy). Équivalent bouton
« Recharger » de l'interface et de `POST /api/app/refresh`.

Exemple : `refresh()`

### `restart`

Redémarre Joyflow : les sous-systèmes sont arrêtés proprement (boutons
relâchés, serveur arrêté) puis une nouvelle instance est lancée
automatiquement.

Exemple : `restart()`

### `quit`

Ferme Joyflow proprement : les boutons maintenus et le glisser-déposer sont
relâchés, le serveur et le contrôleur sont arrêtés.

Exemple : `quit()`

## Règles des actions analogiques

Une action avec `trigger = "analog"` doit :

- être liée à `left_stick`, `right_stick`, `lt` ou `rt` (sans `button`, elle
  reste valide mais n'est jamais déclenchée) ;
- ne contenir que `move` et/ou `scroll` ;
- ne pas contenir de `sleep`.

Une action avec `trigger = "press"`, `"release"` ou `"hold"` ne peut pas
contenir `move` ou `scroll`.

## Ajouter une commande (développeur)

Le registre unique est `src/joyflow/domain/commands.py` (`COMMANDS`). Ajoute
une `CommandSpec` avec ses paramètres, puis l'exécution dans
`src/joyflow/services/executor.py`. Ajoute un test dans
`tests/test_commands.py` et mets à jour ce fichier.
