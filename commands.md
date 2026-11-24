# Commandes Joyflow

Les commandes sont écrites dans `data/<profil>/actions.toml`, dans le tableau
`commands` d'une action. Une action peut enchaîner plusieurs commandes :

```toml
[[action]]
name = "double_click_drag"
mode = "desktop"
button = "b"
commands = [
  'click(button="left", count=2)',
  "sleep(ms=120)",
  "drag()",
]
```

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

### `scroll`

Commande **analogique** : fait défiler avec l'axe vertical du stick ou une
gâchette. Pousser le stick vers le haut fait défiler vers le haut.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `amount` | nombre 1..200 | `9` | Crans de molette par seconde à pleine inclinaison |
| `curve` | nombre 0.5..4 | `1.8` | Courbe de réponse |
| `deadzone` | nombre 0..0.6 | `0.18` | Zone morte radiale |
| `invert` | booléen | `false` | Inverse le sens |

### `scroll_steps`

Défilement fixe, utilisable sur un bouton.

| Paramètre | Type | Défaut | Description |
|---|---|---|---|
| `amount` | entier -20..20 | `3` | Crans, positif = haut |

Exemple : `scroll_steps(amount=-3)`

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

Exemple : `mode(name="scroll")`

### `joy`

Active, désactive ou bascule le contrôle Joy. Désactiver Joy relâche
immédiatement le glisser-déposer et les boutons maintenus.

| Paramètre | Type | Défaut |
|---|---|---|
| `value` | `toggle`, `on`, `off` | `toggle` |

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

## Règles des actions analogiques

Une action avec `trigger = "analog"` doit :

- être liée à `left_stick`, `right_stick`, `lt` ou `rt` ;
- ne contenir que `move` et/ou `scroll` ;
- ne pas contenir de `sleep`.

Une action avec `trigger = "press"`, `"release"` ou `"hold"` ne peut pas
contenir `move` ou `scroll`.

## Ajouter une commande (développeur)

Le registre unique est `src/joyflow/domain/commands.py` (`COMMANDS`). Ajoute
une `CommandSpec` avec ses paramètres, puis l'exécution dans
`src/joyflow/services/executor.py`. Ajoute un test dans
`tests/test_commands.py` et mets à jour ce fichier.
