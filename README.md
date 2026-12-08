# ATK — ARLU Dev Tools Kits (v0.1.0)

Sauvegardes ZIP, environnements virtuels et serveur MCP de développement.

## Installation

Installez Python 3.12 ou plus récent, puis lancez ATK.

- Windows — `py -3 ATK_launcher.py`
- Linux et macOS — `python3 ATK_launcher.py`

Le lanceur crée le dossier `.venv` à côté du script, installe les paquets de
`requirements.txt` compatibles avec votre système, puis ouvre l’interface.
Aux lancements suivants, il réutilise cet environnement et complète les dépendances
si nécessaire. La première installation nécessite une connexion au dépôt de paquets.
Sous Debian ou Ubuntu, installez aussi le paquet `python3-venv` si votre Python le nécessite.

## Ligne de commande

```bash
python ATK_launcher.py create MonProjet
python ATK_launcher.py import /chemin/vers/dossier --name MonProjet
python ATK_launcher.py list
python ATK_launcher.py backup MonProjet
python ATK_launcher.py backups MonProjet
python ATK_launcher.py restore MonProjet 2026-12-08_20-30-00.zip
python ATK_launcher.py venv MonProjet
python ATK_launcher.py install MonProjet
python ATK_launcher.py serve MonProjet --level development
```

Les projets sont créés dans `Documents/ATK/`. La variable `ATK_HOME` permet de choisir
un autre dossier.

## Connecter un agent

1. Démarrer le serveur (onglet « Serveur MCP » ou `serve`).
2. Ajouter au client le contenu de `Mcp/client_config.json` (format `mcpServers` ; certains
   clients utilisent un autre format). Le client doit gérer HTTP Streamable et un en-tête
   `Authorization`.
3. Donner à l'agent le prompt (`Mcp/prompt.txt`).

`client_config.json` et `token.json` contiennent le jeton du projet : ne pas les partager.

## Sécurité : à lire

- **ATK n'est pas un bac à sable.** Aux niveaux Développement et Avancé, l'agent peut exécuter
  du Python avec vos droits (`run_python`) : il peut alors lire, modifier ou supprimer tout ce
  que vous pouvez, **sans passer par les confirmations d'ATK**. Les confirmations et les filtres
  de chemins encadrent les outils, pas le code exécuté. Pour du code non fiable : niveau
  Lecture, ou machine virtuelle / conteneur.
- Niveau par défaut : Développement.
- Écoute sur 127.0.0.1 uniquement, jeton obligatoire.
- `create_venv`, `install_dependencies` et `restore_backup` demandent votre accord à chaque
  appel. Sans interface ni terminal interactif, ils sont refusés.
- Le masquage des secrets dans les sorties et journaux est un filtre au mieux.

## Comportement des sauvegardes

- Les exclusions (`.venv`, `node_modules`, caches) sont réglables ; « sauvegarde complète »
  les ignore.
- Les liens symboliques ne sont pas archivés (ils sont signalés).
- La restauration crée d'abord une sauvegarde de sécurité, remplace `source/`, et conserve
  les éléments exclus et les liens existants.

## Tests

```bash
.venv/bin/python -m pytest                  # Linux et macOS
.venv\Scripts\python.exe -m pytest          # Windows
```

L'état de la version et ce qui reste à faire sont décrits dans `docs/ETAT_v0.1.md`.

### Interface graphique

L’interface PySide6 propose une navigation latérale, une recherche de projets,
un journal d’activité repliable et une apparence claire ou sombre mémorisée.
Le bouton **Thème clair / sombre** change le thème ; **Projets** ferme le projet actif et
revient à l’accueil. Les vues restent accessibles par défilement dans les petites
fenêtres (taille minimale : 820 × 650).

Le système de design est regroupé dans `interface/design.py` : palettes,
espacements, rayons, icônes vectorielles, composants et transitions de 160 ms.
Les analyses de l’environnement s’exécutent en arrière-plan. Les effets de verre
utilisent des surfaces translucides internes : aucun flou du bureau dépendant
de Windows ou macOS n’est activé. Les bordures de fenêtre restent natives. Les confirmations, formulaires,
messages et sélecteurs de dossiers sont intégrés dans la fenêtre principale,
avec un fond assombri et un focus clavier limité au panneau actif. Échap
ferme le panneau sans valider l’action.

Aperçus : [accueil clair](docs/previews/projects-light.png) et
[environnement sombre](docs/previews/environment-dark.png).

Tests de l’interface sans écran :

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_interface.py -q
```

Ces tests utilisent des projets temporaires : navigation des cinq pages du
projet, deux thèmes, redimensionnement, recherche, fermeture/réouverture,
sauvegarde/vérification/comparaison/restauration/suppression, paramètres,
démarrage/arrêt MCP et annulation des dialogues au clavier. Le rendu natif des
fenêtres doit également être vérifié sur macOS et Windows avant distribution.

### Emplacements des projets

L’accueil mémorise les emplacements dans **`<dossier ATK>/projects.txt`**
(`ATK_HOME/projects.txt` si la variable `ATK_HOME` est définie).
C’est un fichier texte UTF-8 : un chemin absolu par ligne, lisible, modifiable et
copiable directement. Il contient les emplacements, pas une copie des sources.

Au lancement, ATK combine les chemins enregistrés avec les projets détectés dans
son dossier habituel, sans parcourir récursivement le disque. Les projets créés,
importés ou ouverts via l’interface sont mémorisés automatiquement. La liste
montre leur emplacement pour distinguer les projets portant le même nom ; la
recherche porte aussi sur le chemin. Les disques déconnectés et dossiers absents
restent dans le fichier, avec une entrée « indisponible » dans l’accueil.

Les contrôles utilisent désormais une hauteur de 32 px, des champs plus compacts
et des boutons à largeur adaptée au texte. Les marges entre sections sont
conservées pour libérer de l’espace visuel.

### Shop — scripts GitHub

Ouvrez un projet puis l’onglet **Shop** dans la barre latérale. Recherchez un outil,
consultez son dépôt avec **Voir sur GitHub**, puis cliquez sur **Installer**.
Le catalogue initial contient :

- [QRNativeGen](https://github.com/LukeCOULON/native_qrcode_pygenerator) : installe
  `qrnativegen.py` dans `source/`. Depuis ce dossier, lancez par exemple
  `python qrnativegen.py https://example.com --save qrcode.png`.
- [Web Deploy Kit](https://github.com/LukeCOULON/web_deploy_kit) : installe
  `deploy.py` et `web_deploy/` dans `source/`. Depuis ce dossier, lancez
  `python deploy.py`. Python avec Tkinter est nécessaire ; Caddy et cloudflared
  s’installent séparément selon les fonctions souhaitées.

Sous Linux et macOS, utilisez `python3` si la commande `python` est absente.
Le bouton **Ouvrir source/** ouvre le dossier du projet dans l’explorateur.

Le téléchargement se fait en arrière-plan depuis la branche `main` de GitHub,
avec une révision fixée avant de récupérer l’archive. Git n’est pas nécessaire.
Le shop ne lance pas les scripts et n’installe pas leurs dépendances.
Il refuse d’écraser des fichiers ou dossiers existants, ainsi que les liens et
les chemins sortant de l’archive. Une erreur ou une annulation retire les fichiers
ajoutés par l’installation. Le bouton **Annuler l’installation** est en bas du catalogue.

La révision, la date et les empreintes des fichiers sont conservées dans
`ATK_core/shop/<outil>/manifest.json`, avec le README et la licence lorsqu’ils
sont fournis par le dépôt. L’état installé est mémorisé par projet. Cette première
version propose l’installation, sans mise à jour ni désinstallation automatique.
Le catalogue peut être enrichi dans `core/shop.py`.

### Gestion des projets et sauvegardes automatiques

Sur l’accueil, sélectionnez un projet puis choisissez **Afficher** pour l’ouvrir
avec le gestionnaire de fichiers de l’OS, **Déplacer** pour choisir un dossier de
destination avec le dialogue natif, ou **Supprimer** pour l’envoyer à la corbeille
après confirmation. Le déplacement conserve le contenu et actualise
`projects.txt`. Un dossier du même nom déjà présent à destination bloque
l’opération. L’importation et l’ouverture d’un dossier utilisent aussi le
sélecteur de dossiers natif.

Dans **Paramètres** du projet, activez les sauvegardes automatiques et réglez
l’intervalle en minutes (1 à 10 080). ATK crée une archive de `source/` à chaque
intervalle tant que le projet est ouvert et l’application en marche. Si une autre
opération est en cours, la sauvegarde attend qu’elle se termine. La liste des
sauvegardes et le journal se mettent à jour après création.

### Guide local du serveur MCP

Après avoir démarré le serveur, cliquez sur **Ouvrir le guide MCP**. La page
s’ouvre dans le navigateur à `http://127.0.0.1:<port>/` et explique la copie de
la configuration, du prompt et le test de connexion. Cette page ne contient pas
le jeton ; l’endpoint `/mcp` conserve son authentification Bearer.
