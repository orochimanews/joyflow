# Boutons et axes de la manette

Joyflow utilise un vocabulaire unique, indépendant du modèle de manette. Le
mapping brut (index SDL/pygame) se règle dans `data/<profil>/gamepad.toml` et se
vérifie en direct sur la page **Manette** de l'interface.

## Boutons numériques

| Nom | Usage habituel |
|---|---|
| `a` | Bouton bas / croix (PlayStation) |
| `b` | Bouton droite / rond |
| `x` | Bouton gauche / carré |
| `y` | Bouton haut / triangle |
| `lb` | Gâchette haute gauche (L1) |
| `rb` | Gâchette haute droite (R1) |
| `l3` | Clic du stick gauche |
| `r3` | Clic du stick droit |
| `dpad_up` | Croix directionnelle haut |
| `dpad_down` | Croix directionnelle bas |
| `dpad_left` | Croix directionnelle gauche |
| `dpad_right` | Croix directionnelle droite |
| `back` | Select / View (Xbox) |
| `start` | Start / Options |
| `guide` | Xbox / PS / Home |
| `share` | Share (Xbox Series) |

## Axes analogiques

| Nom | Description |
|---|---|
| `left_stick` | Stick gauche (vecteur X/Y) |
| `right_stick` | Stick droit (vecteur X/Y) |
| `lt` | Gâchette gauche, normalisée 0..1 |
| `rt` | Gâchette droite, normalisée 0..1 |

Les gâchettes peuvent aussi servir de boutons : au-delà de
`triggers.threshold`, le moteur synthétise un appui. Un `trigger = "analog"`
sur `lt`/`rt` fournit une valeur continue.

## Alias acceptés

| Alias | Nom canonique |
|---|---|
| `cross`, `circle`, `square`, `triangle` | `a`, `b`, `x`, `y` |
| `l1`, `r1`, `l2`, `r2` | `lb`, `rb`, `lt`, `rt` |
| `left_shoulder`, `right_shoulder` | `lb`, `rb` |
| `left_trigger`, `right_trigger` | `lt`, `rt` |
| `left_stick_button`, `right_stick_button` | `l3`, `r3` |
| `up`, `down`, `left`, `right` | `dpad_up`, `dpad_down`, `dpad_left`, `dpad_right` |
| `select` | `back` |
| `options` | `start` |
| `home`, `xbox`, `ps` | `guide` |
| `misc1` | `share` |

## Mapping par défaut (Xbox / XInput)

Vérifié sur une manette **Xbox One for Windows** (SDL2) : 16 boutons, 6 axes,
1 hat.

```toml
[device]
index = 0
name = ""

[buttons]
a = 0
b = 1
x = 2
y = 3
lb = 4
rb = 5
back = 6
start = 7
guide = 8
l3 = 9
r3 = 10
share = 15

[hat]
index = 0

[axes]
left_x = 0
left_y = 1
right_x = 2
right_y = 3
lt = 4
rt = 5

[triggers]
raw_min = -1.0
threshold = 0.5
```

La croix directionnelle est lue depuis le hat SDL (pas des boutons bruts).
`raw_min` indique la valeur brute d'une gâchette au repos : `-1.0` pour la
plupart des manettes XInput, `0.0` pour certaines manettes DirectInput.

Le bouton `share` (sous le bouton guide des manettes Xbox Series) remonte en
index brut 15 avec SDL ≥ 2.24 (backend RawInput/HIDAPI) ; il n'existe pas via
XInput. Vérifie l'index réel sur la page **Manette**.

## Adapter une manette générique

1. Branche la manette et ouvre la page **Manette**.
2. Appuie sur chaque bouton : l'index surligné est l'index brut.
3. Modifie `[buttons]` et `[axes]` dans `gamepad.toml`.
4. Clique **Recharger** (ou recharge le profil).
5. Si un axe est inversé, ajoute par exemple `left_y = true` dans `[invert]`.
6. Si les gâchettes sautent, ajuste `triggers.raw_min` puis `threshold`.

Le champ `[device].name` filtre les périphériques par sous-chaîne de nom ;
laisse-le vide pour accepter la première manette. `[device].index` priorise un
périphérique quand plusieurs sont branchés.

## Utilisation dans les fichiers d'actions

```toml
[[action]]
name = "cursor_move"
mode = "normal"
button = "left_stick"   # axe
trigger = "analog"      # obligatoire pour move/scroll
commands = ['move(speed=1150)']

[[action]]
name = "click_left"
mode = "normal"
button = "a"            # bouton numérique
commands = ['click(button="left")']

[[action]]
name = "shoot"
mode = "normal"
button = "rt"           # gâchette utilisée comme bouton
trigger = "press"
commands = ['click(button="left")']
```

Types de déclenchement :

- `press` : au moment de l'appui (défaut d'un bouton).
- `release` : au relâchement.
- `hold` : appui puis répétition toutes les `repeat_ms` millisecondes.
- `analog` : valeur continue à chaque tick (sticks et gâchettes).

`button` est facultatif : vide (`button = ""`) ou absent, l'action est conservée
sans liaison manette (étiquette « Non liée » dans la page **Actions**) et n'est
jamais déclenchée.

Voir aussi : [commands.md](commands.md), [README.md](README.md).
