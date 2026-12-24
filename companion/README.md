# Compagnon Manuel Feralas (WoW Forever Guilde)

Application de bureau (Tauri 2) qui installe l'addon dans le dossier du jeu, surveille le fichier `SavedVariables`
qu'il écrit à chaque déconnexion ou `/reload`, et envoie le code d'export au site. Cahier des charges, étape 11.

- `core/` : bibliothèque Rust sans interface, testée par `cargo test` (dossier WoW, SavedVariables, addon embarqué,
  API du site, boucle de synchronisation, complétion depuis le site).
- `app/` : interface React + `src-tauri/` (fenêtre, barre des tâches, surveillance de fichier, mise à jour).

Dans l'autre sens, au lancement et jeu fermé, le compagnon recopie dans `SavedVariables` l'état fusionné que le site
a de chaque personnage (toutes installations), avec une marque `seed` pour que le site ne compte rien deux fois :
une réinstallation ou un second PC ne repart jamais de zéro. Le fichier est lu et réécrit par `core/src/luatable.rs`.

Hôtel des ventes (`core/src/auctions.rs`) : si l'addon tiers NaowhForever est installé, son dernier scan complet
(`ahPrices` dans `SavedVariables/NaowhForever.lua`) part au site à chaque nouveau scan, pour qui en a le droit
(`/api/sync/auctions/rights/`, tous les membres). Chez les autres, le fichier n'est pas lu et
rien n'est envoyé ; un échec ici ne touche jamais à l'envoi des personnages. Le site en tire la page `/hv`.
Auctionator est lu aussi (`AUCTIONATOR_PRICE_DATABASE` dans `SavedVariables/Auctionator.lua`, une chaîne CBOR par
royaume) : le dernier jour où une bonne part de la base a été vue (un scan complet, pas des recherches) part au
site, daté de l'écriture du fichier, sans nombre d'enchères (Auctionator compte des quantités), seulement si le
fichier a été écrit le jour du scan ou le lendemain (une base plus ancienne ne part pas) ; il repart dès que
les prix de ce jour ont changé (un second scan le même jour). Qui a les deux addons envoie les deux ; le site écarte les scans trop proches.
À chaque passage, le compagnon dit aussi au site ce qu'il a fait de ces fichiers
(`POST /api/sync/auctions/reports/` : envoyé, rien de nouveau, base illisible et pourquoi, aucun fichier),
seulement quand le constat change ; le GM les lit sur la page `/tests` du site.

## Utiliser le compagnon

Au premier lancement, choisis le dossier `_forever_`, puis ouvre **Profil › Compagnon** sur le site pour
obtenir le code de liaison. Si tu utilises déjà le compagnon, ta liaison et tes réglages sont conservés.

- **Aperçu** distingue le dernier contrôle des fichiers du dernier envoi reçu par le site. Après un
  `/reload` ou une déconnexion, le compagnon vérifie automatiquement tes exports. **Envoyer au site**
  relance ce contrôle et l’envoi des nouveaux scans de prix.
- **Site → Jeu** indique le nombre de recettes et la date du catalogue installé. Pour le récupérer,
  quitte complètement WoW, choisis **Récupérer** et confirme. La récupération se fait aussi au démarrage
  du compagnon si le jeu est fermé. Relance WoW et tape `/mf metiers` pour consulter les recettes.
- **Journal** conserve sur ce PC jusqu’à 80 événements. Déplie une ligne pour connaître le résultat par
  compte et par personnage. Les contrôles identiques successifs sont regroupés. Changer de dossier de
  jeu ou dissocier l’appareil efface cet historique.
- **Réglages** permet de choisir le dossier du jeu, gérer le démarrage automatique et les notifications,
  vérifier les mises à jour, réinstaller l’addon ou dissocier cet appareil.

Fermer la fenêtre laisse le compagnon actif. Sur l’icône près de l’horloge, un point bleu indique une
opération en cours et un point orange signale un problème. Quand la fenêtre est en arrière-plan, seules
les alertes demandant une intervention déclenchent une notification. Utilise **Quitter** dans le menu de
l’icône pour arrêter le compagnon.

## Développer

Prérequis : Rust (rustup), Node 20, et sous Linux les bibliothèques Tauri
(`libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev libxdo-dev libssl-dev patchelf`).

```sh
cd companion/core && cargo test               # le cœur, sans interface
cd companion/app && npm install && npm run tauri dev   # l'application, pointée sur le site réglé dans la fenêtre
```

## Emblème du tabard

Le dessin de référence est dans `app/src-tauri/icons/source.svg`. Après une modification, lancer
`npm run icons` depuis `companion/app` pour régénérer les icônes du compagnon, du site et le fichier
`Tabard.tga` de l'addon. Le jeu utilise ce dernier dans les fenêtres, la minicarte et la liste des addons.

## Publier

Un tag `companion-vX.Y.Z` déclenche `.github/workflows/companion-release.yml` : construction Windows (NSIS) et
macOS (universel), artefacts de mise à jour signés, zip de l'addon seul, release GitHub. Le site lit la dernière
release pour afficher les liens de téléchargement (`/api/sync/release/`).

Avant la première release : générer la paire de clés de mise à jour (`npm run tauri signer generate`), mettre la clé
publique dans `app/src-tauri/tauri.conf.json` (`plugins.updater.pubkey`) et la clé privée dans les secrets GitHub
`TAURI_SIGNING_PRIVATE_KEY` / `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`. Le même numéro de version doit figurer dans
`app/package.json`, `app/src-tauri/Cargo.toml`, `app/src-tauri/tauri.conf.json`, `core/Cargo.toml`, le tag, et côté
addon dans `WoWForeverGuilde.toc` (`## Version`) et `Core.lua` (`CODE_VERSION`, qu'un test garde égale au `.toc`).
Les notes de la version, pour les joueurs, vont dans `ns.CHANGELOG` (`Locales/frFR.lua`) : un test les exige.

## Mise à jour automatique

Au lancement, toutes les 10 minutes et après chaque synchronisation (pas plus d'une fois toutes les 2 minutes), le
compagnon lit `latest.json` de la dernière release GitHub (`plugins.updater.endpoints`) ;
s'il existe une version plus récente, il la télécharge, l'installe et redémarre. L'addon embarqué suit, puisqu'il
est compilé dans l'exécutable. Exception : la 0.1.0 ne contenait pas cette vérification, il faut la remplacer à la
main par un installeur plus récent. L'adresse du site est `https://wow.koj.dev` par défaut, modifiable dans la fenêtre.
