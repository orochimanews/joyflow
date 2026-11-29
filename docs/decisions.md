# Décisions techniques

## ADR-001 — pygame/SDL2 pour la manette

**Décision** : lire la manette via pygame 2 (SDL2), en mappant les index bruts.

**Pourquoi** : supporte XInput et DirectInput, hotplug, hats, axes ; wheels
Windows fiables ; pas de compilation. Les mappings propriétaires (vgamepad,
inputs, XInput ctypes) couvrent moins de manettes génériques.

**Conséquences** : il faut pomper les événements SDL (thème du driver `dummy`
pour rester headless), et fournir un mapping configurable par profil. Une
manette PlayStation est reconnue comme périphérique SDL mais ses libellés
peuvent différer : les alias (`cross`, `l1`...) et la page Manette compensent.

## ADR-002 — pynput pour souris/clavier

**Décision** : backend `PynputDesktop` derrière l'interface `DesktopInput`.

**Pourquoi** : API simple, injection via SendInput, raccourcis et touches média
intégrés, pas de service natif à compiler. Remplaçable par une implémentation
ctypes/SendInput si besoin d'exclusions ou de jeux.

## ADR-003 — CustomTkinter pour la fenêtre de contrôle

**Décision** : petite fenêtre native CustomTkinter (commutateur Joy, mode
courant, état manette). Pas d'API HTTP locale, plus d'UI web, plus de
Pywebview. (Remplace l'ancien ADR-003 « FastAPI + Pywebview + Vite », supprimé
avec le frontend et l'API.)

**Pourquoi** : le pilotage se règle dans les TOML de `data/` ; l'interface
n'a que trois choses à montrer/faire. Une fenêtre Tk native démarre
instantanément, n'embarque pas WebView2 ni un bundler, et CustomTkinter est
déjà une dépendance des overlays.

**Conséquences** : pas de port réseau (plus de conflit d'instance) ; l'instance
unique est garantie par un verrou fichier. Ajouter une fonction à la fenêtre
signifie modifier `ui/window.py` — assumé, la fenêtre reste volontairement
minimale.

## ADR-004 — TOML : profils lus, settings réécrits

**Décision** : `actions/*.toml`/`gamepad.toml`/`profile.toml` sont la source
de vérité, jamais réécrits par l'UI. `settings.toml` est géré par l'application.

**Pourquoi** : préserver les commentaires et l'édition manuelle. Les profils
sont du contenu utilisateur, les settings un état applicatif.

**Conséquences** : les commentaires de `settings.toml` sont perdus à chaque
sauvegarde (changement de profil) ; les profils ne se rechargent pas
automatiquement (commande `refresh()` / redémarrage).

## ADR-005 — DSL de commandes en chaînes

**Décision** : `commands = ['click(button="left")', "sleep(ms=100)"]`.

**Pourquoi** : compact et lisible dans TOML, facile à documenter et à valider.
Un parseur strict avec registre de paramètres détecte les fautes de frappe.

**Alternatives rejetées** : tables inline `{cmd="click", button="left"}`
(verbeux, moins agréable) ; JSON (moins TOML-native).

## ADR-006 — Threads dédiés

**Décision** : thread contrôleur 125 Hz + worker d'actions.

**Pourquoi** : `sleep` ou une action lente ne doit pas geler le curseur ; SDL
doit être pompé régulièrement. Les mouvements analogiques restent inline pour
utiliser le dernier vecteur.

**Conséquences** : verrous et `release_all()` obligatoires lors des transitions
(désactivation, déconnexion, erreur) pour éviter une souris bloquée.

## ADR-007 — PyInstaller one-file

**Décision** : un exe unique, fenêtre et ressources embarquées, données à la
racine.

**Pourquoi** : simplicité de distribution ; le dossier `data/` partagé évite de
dupliquer les profils entre dev et build.

**Conséquences** : démarrage un peu plus lent, taille ~60–80 Mo. L'exe non
signé déclenche SmartScreen.

## ADR-008 — SQLite pour journal/stats

**Décision** : SQLModel + SQLite, tables `event_log` et `action_stat`.

**Pourquoi** : requêtes simples, zéro service externe, lisibilité et tests
faciles. Les stats servent le tableau de bord.

**Conséquences** : pas de migrations versionnées ; purge manuelle à prévoir si
le journal devient gros.

## ADR-009 — Journal en mémoire, SQLite supprimé

**Décision** : remplacer SQLModel/SQLite par `EventJournal` (`services/journal.py`)
: deque borné + compteurs, trace texte optionnelle via `JOYFLOW_JOURNAL_FILE`.

**Pourquoi** : la fenêtre ne lisait jamais le journal ni les stats, la
persistance ne servait qu'aux tests, et SQLModel/SQLAlchemy coûtaient une
dépendance lourde pour deux tables. Les tests assertent désormais sur l'API
mémoire (`recent_events`, `top_actions`), sans fichier ni disque.

**Conséquences** : historique perdu à l'arrêt (par conception) ; plus de
migrations ni de purge ; `joyflow.db` devient inutile et peut être supprimé.
