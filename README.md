# WoW Forever — plateforme de guilde

Petit site privé pour la guilde sur *World of Warcraft: Forever* : qui joue quoi, qui a quels métiers,
agenda des sorties. Le cahier des charges complet est dans [`docs/cahier-des-charges.md`](docs/cahier-des-charges.md).

```
backend/    Django 5.2 + DRF (API, admin, bientôt le bot Discord)
frontend/   Vite + React + TypeScript + Tailwind
deploy/     Docker Compose, Caddyfile, sauvegardes
docs/       cahier des charges
```

## Développement local

Prérequis : [uv](https://docs.astral.sh/uv/), Node 20.19+ (ou 22), Docker.

```sh
# 1. PostgreSQL (facultatif : sans DATABASE_URL, Django utilise un SQLite local)
docker compose -f deploy/compose.dev.yml up -d

# 2. Backend
cd backend
cp ../deploy/.env.example .env      # puis remplir la partie Discord, mettre DJANGO_DEBUG=true
# Django lit backend/.env tout seul ; pour PostgreSQL ajouter DATABASE_URL=postgres://wow:wow@localhost:5432/wow
uv run python manage.py migrate
uv run python manage.py seed_gamedata # classes, races, spés, métiers (rejouable)
uv run python manage.py runserver     # http://localhost:8000

# 3. Frontend (dans un autre terminal)
cd frontend
npm install
npm run dev                           # http://localhost:5173, proxy /api → :8000
```

En développement, `SITE_URL` vaut `http://localhost:8000` et `FRONTEND_URL` vaut `http://localhost:5173` :
l'URL de retour OAuth à déclarer côté Discord est donc `http://localhost:8000/api/auth/discord/callback/`.

### Commandes utiles

| Où | Commande | Rôle |
|---|---|---|
| backend | `uv run pytest` | tests |
| backend | `uv run ruff check . && uv run ruff format .` | lint + format |
| backend | `uv run python manage.py createsuperuser` | accès à `/admin/` (demande un ID Discord) |
| backend | `uv run python manage.py seed_gamedata` | recharge les données de référence sans toucher aux ajouts manuels |
| backend | `uv run python manage.py discord_setup_channels` | crée les salons agenda / demande-de-craft en lecture seule et les enregistre (rejouable) |
| backend | `uv run python manage.py runbot` | lance le bot Discord (outbox, rappels, commandes slash, révocation, synchro de l'onglet Événements) |
| backend | `uv run python manage.py scan_reminders --dashboard [--loop --interval 60]` | traite les titres du lundi, les rappels et les phases des sondages, puis prépare le classement hebdomadaire et la progression des primes |
| backend | `uv run python manage.py import_gamedata` | télécharge les tables du client WoW Forever (wago.tools) et importe objets, sets, enchantements, talents, recettes (~2 min, rejouable) ; les objets que le client connaît sans fiche dans aucune table (ajouts de Forever envoyés en jeu par le serveur) sont demandés à Wowhead, une fois, y compris ceux que Wowhead ne connaît pas (premier import plus long ; `--force-download` les redemande tous, pour reprendre les noms traduits et les objets ajoutés depuis) |
| backend | `uv run python manage.py blizzard_probe --character prenom-nom` | sonde l'API Battle.net de Forever (fiche, sous-ressources, guilde) et écrit les JSON dans `data/blizzard/` ; `blizzard_import` archive tout le monde (identifiants dans `.env`) |

En production : `docker compose exec web python manage.py import_gamedata` après la première mise en ligne, puis
à chaque patch du jeu. Les ajouts manuels faits dans l'admin (lignes « gérées à la main ») sont conservés.
| frontend | `npm test` / `npm run lint` / `npm run format` | tests, lint, format |
| frontend | `npm run gen:api` | régénère `openapi.json` et `src/api/schema.d.ts` depuis le backend |

L'API est documentée sur `http://localhost:8000/api/docs/` (Swagger).

Sans application Discord, on peut tester en créant un superutilisateur puis en se connectant sur
`/admin/login/` : la session est reconnue par le site.

## Application Discord

Dans le [Discord Developer Portal](https://discord.com/developers/applications), créer une application :

1. **OAuth2** : récupérer *Client ID* et *Client Secret*, ajouter l'URL de retour dans *Redirects*.
2. **Bot** : créer le bot, copier son token, activer l'intent privilégié *Server Members*. Inviter le bot sur le
   serveur avec les scopes `bot` et `applications.commands`, et les permissions *Voir les salons*, *Envoyer des
   messages*, *Gérer les messages*, *Intégrer des liens*, *Lire l'historique*, *Créer des événements* et
   *Gérer les événements* (onglet Événements synchronisé avec l'agenda ; Discord sépare les deux), *Gérer les salons* et *Gérer les rôles* (commandes de
   configuration). Puis `manage.py discord_setup_roles` et `manage.py discord_setup_channels` créent les rôles
   et les salons `#agenda` / `#demande-de-craft` (lecture seule pour les membres) et les enregistrent dans
   Guilde › Paramètres, où le GM peut aussi choisir les salons dans une liste.
3. Activer le *mode développeur* dans Discord pour copier l'ID du serveur, des rôles autorisés et du premier GM.

Les variables à remplir sont décrites dans [`deploy/.env.example`](deploy/.env.example).

## Addon du jeu

`addon/WoWForeverGuilde/` est l'addon WoW (Lua pur + LibDeflate) qui collecte la progression de chaque personnage et
produit le **code d'export** que le site importe (Profil › Importer depuis le jeu), ou que le compagnon enverra tout
seul. Cahier des charges, étape 11.

- **Installation à la main** (tant que le compagnon n'existe pas) : copier le dossier `WoWForeverGuilde` dans
  `World of Warcraft/_forever_/Interface/AddOns/`, puis `/mf` en jeu (l'addon s'affiche « Manuel Feralas », le nom de la guilde).
- **Carte de la guilde** : chaque membre qui coche « Partager ma position » dans `/mf` apparaît en point couleur de
  classe sur la carte du monde des autres (survol : nom, niveau, zone, talents ; clic : inviter ou chuchoter). Les
  membres de ton groupe ou de ton raid n'ont pas de point : le jeu les affiche déjà. Les positions circulent par
  messages addon dans le canal de guilde, jamais hors du jeu. Avec : points sur la minimap,
  liste « Guilde en jeu » par zone (`/mf qui`, roster + positions), recherche de groupe (`/mf lfg texte`) et appel à
  l'aide manuel (bouton ou `/mf sos`, jamais automatique).
- **Wanted** : un joueur adverse qui tue un membre prend un point de prime, encaissé et remis à zéro quand
  la guilde l'abat (il quitte le tableau jusqu'à sa prochaine victime) ; l'avis de décès
  porte la prime, une tête de mort rouge marque 5 min sur la carte l'endroit où il a frappé, et `/mf wanted` liste les
  têtes mises à prix. Quand un membre (ou son groupe) abat un recherché, lu dans le message de victoire honorable,
  tout le monde a le toast « Prime encaissée » et la tête de mort se déplace ; à la connexion, un guildien transmet
  le tableau à celui qui arrive. Tout circule par les mêmes messages addon de guilde. Sur le site : page `/wanted`
  (détail de chaque ennemi, chasseurs de primes, membres les plus tués), tableau Wanted et classements « Joueurs
  abattus » et « Primes encaissées » sur la page Classements, Roxor hebdo « Chasseur de primes », carte « Tête mise
  à prix » à côté des Roxors ; le compagnon recopie le tableau de la guilde dans l'addon au lancement, jeu fermé ; le
  GM retire un nom dans l'administration.
- **Hôtel des ventes** (tous les membres) : le compagnon de chaque membre envoie chaque scan complet fait en jeu avec l'addon NaowhForever ou avec Auctionator (sans nombre d'enchères pour ce dernier)
  (`POST /api/sync/auctions/`) ; tout hôtel dont le nom contient « pvp » est le même hôtel « PvP » (même jeu de règles), deux scans d'un hôtel sont espacés d'au moins 30 minutes (le premier reçu reste), un scan qui compte moins de 60 % des objets du dernier scan de l'hôtel est refusé comme partiel, tous gardés 14 jours, puis un par jour jusqu'à six mois, puis supprimés ; la page `/hv` liste le dernier scan, la variation de chaque prix depuis le scan
  précédent, 24 h ou 7 jours, et la courbe de prix par objet (prix et nombre d'enchères, lecture au survol, 7 jours
  / 30 jours / tout). Favoris : chacun suit les objets qu'il veut (étoile à côté de
  « Historique », 500 au plus) et le filtre « Mes favoris » ne montre qu'eux, ceux qui n'ont plus d'enchère compris.
  Notre addon n'intervient pas.
- **Métiers et commandes (0.9.0)**. Appliquer les migrations Django (`uv run python manage.py migrate`) et
  charger le catalogue avec `import_gamedata` s'il est vide. Mettre à jour le compagnon et l'addon, puis utiliser
  « Aperçu › Récupérer » avec le jeu fermé (« Compléter depuis le site » en 0.9.0).
  Ouvrir chaque métier en jeu pour relever les recettes connues.
  Dans `/mf metiers`, « Manquante » signifie qu'aucun artisan connu ne possède la recette et que tous les
  relevés du métier ont au plus 14 jours. Sinon, une recette sans artisan reste « À vérifier ».
  Le nombre d'objets demandés est arrondi au lot supérieur pour calculer les composants. Les sacs sont lus
  localement, hors banque. Seules les quantités promises accompagnent la demande. Le compagnon transmet
  les actions après un `/reload` ou une déconnexion. Le retour du site, jeu fermé, réconcilie les actions
  avec les commandes de la guilde. Les refus sont visibles dans « Demandes ».
- **Tests hors du jeu** : l'addon tourne dans un environnement WoW simulé (`backend/apps/gamesync/wow_stub.lua`)
  via `lupa` (Lua 5.1, comme le client) : `cd backend && uv run pytest apps/gamesync/test_addon.py`. Une session
  complète y est jouée et le code produit est décodé puis importé par le site.
- **À valider en jeu à la sortie** (4 novembre 2026) : les collecteurs dépendent de l'API du client Forever ; la liste
  de vérification est dans le cahier des charges (talents, fin de rencontre des boss de donjon, sorts de récolte,
  annonces de mort par message addon de guilde).

## Déploiement sur le VPS

```sh
git clone <dépôt> /opt/wow-forever && cd /opt/wow-forever
cp deploy/.env.example deploy/.env && $EDITOR deploy/.env    # domaine, mots de passe, Discord
make deploy MODE=caddy
```

Caddy obtient le certificat HTTPS tout seul (le domaine doit pointer sur le VPS, ports 80 et 443 ouverts).

Les cinq services sont `db`, `web`, `bot`, `scheduler` et `caddy`. Le `scheduler` traite les tâches dues chaque
minute, même si le bot est arrêté. Le bot vide la file d'envoi lorsqu'il tourne.

Le même service prépare en base le classement hebdomadaire par joueur et les compteurs des primes.
Déployer `web` et `scheduler` ensemble avec `make deploy` pour appliquer la migration et démarrer le calcul.
L'accueil lit directement les titres attribués et la dernière prime ouverte. Sa progression dépend du dernier
passage réussi du service. Les détails et les paiements des primes continuent à utiliser les exports.
Si le classement préparé manque, date de la veille à Paris ou a plus de cinq minutes, la page Classements
le recalcule à la demande.

Mises à jour : `make update` (git pull puis build et redémarrage). Sauvegardes : `make backup`, ou
`deploy/backup.sh` dans la crontab. `make help` liste les autres commandes (`down`, `logs`, `ps`, `shell`,
`migrate`, `import-gamedata`…). Le Makefile se lance depuis la racine du dépôt.

### Derrière un nginx déjà présent sur le VPS

Si nginx occupe déjà les ports 80 et 443, Caddy reste dans Compose mais écoute en HTTP sur `127.0.0.1:8080`
et nginx termine le TLS :

```sh
cd /opt/wow-forever
cp deploy/.env.example deploy/.env && $EDITOR deploy/.env   # SITE_DOMAIN n'est pas utilisé dans ce mode
make deploy                                                 # MODE=nginx par défaut
sudo cp deploy/nginx/wow.koj.dev.conf /etc/nginx/sites-available/wow.koj.dev   # adapter le domaine
sudo ln -s /etc/nginx/sites-available/wow.koj.dev /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d wow.koj.dev --redirect   # ajoute le bloc HTTPS au fichier
```

Dans `.env`, mettre `SITE_URL`, `DJANGO_ALLOWED_HOSTS` et `DJANGO_CSRF_TRUSTED_ORIGINS` sur le domaine public en
`https`. Mises à jour : `make update`, ou `make down && make deploy` pour repartir de conteneurs neufs.

### Première mise en ligne

1. `make import-gamedata` (objets, talents, recettes ; ~2 min).
2. Ajouter `https://<domaine>/api/auth/discord/callback/` dans les Redirects de l'application Discord.
3. Se connecter avec Discord : le premier GM est promu, puis Guilde › Paramètres pour vérifier la configuration.
   Les réglages Discord saisis en local se transfèrent avec
   `python manage.py dumpdata guild.guildsettings > guild.json` puis `loaddata` dans le conteneur.
