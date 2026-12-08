# ATK — ARLU Dev Tools Kits (0.2.1)

[English](#english) · [Français](#français)

<a id="english"></a>
## English

ATK is a local PySide6 application for managing development projects, ZIP backups, Python environments, external scripts, and an MCP server. Python 3.12 or newer is required.

### Install and launch

- Windows: `py -3 ATK_launcher.py`
- Linux and macOS: `python3 ATK_launcher.py`

The launcher creates `.venv` beside itself, installs the compatible packages from `requirements.txt`, and opens the interface. An internet connection is needed for the initial package installation. On Debian or Ubuntu, install `python3-venv` if your Python installation needs it. Projects are created under `Documents/ATK/` by default; set `ATK_HOME` to use another directory.

### Command line

```bash
python ATK_launcher.py create MyProject
python ATK_launcher.py import /path/to/folder --name MyProject
python ATK_launcher.py list
python ATK_launcher.py backup MyProject
python ATK_launcher.py backups MyProject
python ATK_launcher.py restore MyProject 2026-12-08_20-30-00.zip
python ATK_launcher.py venv MyProject
python ATK_launcher.py install MyProject
python ATK_launcher.py serve MyProject --level development
```

On systems without a `python` command, use `python3` instead.

### Projects and interface

The sidebar opens the project's **Backups**, **Environment**, **MCP Server**, **Settings**, and **Shop** pages. The home screen can search projects, open a project folder in the operating system's file manager, move a project using the native folder picker, or send it to the system Trash after confirmation. A move updates the project registry. A destination that already contains a folder with the same name is rejected. Folder import and browsing also use the native picker.

Project locations are listed in `<ATK_HOME>/projects.txt`, one absolute UTF-8 path per line. This file records locations, not copies of project files. ATK also discovers projects directly under its default project directory. Missing or disconnected locations remain visible as unavailable entries.

The interface offers light and dark themes, a collapsible activity log, keyboard accessible inline confirmations, and a minimum window size of 820 × 650. Press Escape to cancel an inline dialog. The visual components live in `interface/design.py`.

### Desktop shortcut and moving ATK

Use **Raccourci Bureau** in the sidebar to create a desktop shortcut with the system launcher format. Use **Déplacer ATK** to choose a destination with the native folder picker. ATK closes, then moves its entire installation folder and updates the shortcut it created. Its Python environment is rebuilt on the next launch because virtual environments contain absolute paths. If projects are stored inside the installation, their registered paths are updated; their files and backups move with the folder. The destination must not already contain an `ATK` folder.

### Backups

Backups are ZIP archives of a project's `source/` directory. Exclusions such as `.venv`, `node_modules`, and caches can be edited in **Settings**; a full backup ignores the exclusions. Symbolic links are reported and omitted. Restoring first creates a safety backup and keeps excluded files and existing links.

Enable **Automatic backups** in project **Settings** and choose an interval from 1 to 10,080 minutes. ATK creates them while the project is open and the application is running. If another operation is busy, the backup waits until it finishes. Created archives appear in the backup list and activity log.

### Shop

The Shop installs selected files from GitHub into the active project's `source/` directory:

- [QRNativeGen](https://github.com/LukeCOULON/native_qrcode_pygenerator): installs `qrnativegen.py`. Example from `source/`: `python qrnativegen.py https://example.com --save qrcode.png`.
- [Web Deploy Kit](https://github.com/LukeCOULON/web_deploy_kit): installs `deploy.py` and `web_deploy/`. Run `python deploy.py` from `source/`. It requires Python with Tkinter; Caddy and cloudflared are separate optional programs for specific features.

Use **View on GitHub** to inspect a repository, **Install** to add it, **Cancel installation** to stop a download, and **Open source/** to open the project directory in the system file manager. The Shop downloads a fixed revision from the repository's `main` branch without requiring Git. It does not execute scripts or install their dependencies. Existing files are never overwritten; failed or canceled installs remove files added during that attempt. The revision, date, and file hashes are stored in `ATK_core/shop/<tool>/manifest.json`, together with the repository's README and license when available. Installation state is per project. Automatic updates and removal of Shop tools are not yet provided. The catalog is defined in `core/shop.py`.

### Connect an MCP client

1. Start the server from the **MCP Server** page or with `serve`.
2. Copy the client configuration in ATK or from `Mcp/client_config.json`. It uses the common `mcpServers` format; some clients need a different format. The client must support Streamable HTTP and an `Authorization` header.
3. Copy the agent instructions from ATK or `Mcp/prompt.txt`.
4. Open **MCP Guide** at `http://127.0.0.1:<port>/` for a local setup walkthrough. The MCP endpoint is `/mcp`.

`client_config.json` and `token.json` contain the project token. Keep them private. The guide page does not display the token; `/mcp` requires Bearer authentication.

### Security

**ATK is not a sandbox.** At permission levels that allow `run_python`, an agent can run code with your operating system permissions, including reading, changing, or deleting files outside ATK's confirmation flow. Use the Read level or an isolated virtual machine/container for untrusted code. The server listens only on `127.0.0.1` and requires a token. Sensitive operations can require confirmation; without an interactive interface or terminal, they are denied. Secret masking in output and logs is best effort.

### Update ATK

Use **Update ATK** in the sidebar. ATK compares its local version with the version and revision on the `main` branch of [LukeCOULON/ATK_public](https://github.com/LukeCOULON/ATK_public), then lists files that would change before asking for confirmation. The updater replaces application files, leaving projects, backups, virtual environments, and personal data outside its scope. Restart ATK afterward to load updated code and dependencies.

**Historique ATK** displays the latest 20 entries. The complete journal and installed revision are saved beside the launcher in `.atk_updates/history.json` and `.atk_updates/state.json`. If file replacement fails, already changed files are restored. The GitHub repository must be publicly accessible, or accessible without authentication from this machine.

### Tests

```bash
.venv/bin/python -m pytest                  # Linux and macOS
.venv\Scripts\python.exe -m pytest          # Windows
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_interface.py -q
```

The interface tests use temporary projects and an offscreen Qt backend. Native window behavior should also be checked on macOS and Windows before distribution. Version notes are in `docs/ETAT_v0.1.md`.

---

<a id="français"></a>
## Français

ATK est une application locale PySide6 pour gérer des projets de développement, des sauvegardes ZIP, des environnements Python, des scripts externes et un serveur MCP. Python 3.12 ou plus récent est nécessaire.

### Installation et lancement

- Windows : `py -3 ATK_launcher.py`
- Linux et macOS : `python3 ATK_launcher.py`

Le lanceur crée `.venv` à côté de lui, installe les paquets compatibles de `requirements.txt`, puis ouvre l'interface. La première installation des paquets nécessite une connexion Internet. Sous Debian ou Ubuntu, installez `python3-venv` si votre installation de Python le demande. Par défaut, les projets sont créés dans `Documents/ATK/` ; la variable `ATK_HOME` permet de choisir un autre dossier.

### Ligne de commande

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

Si la commande `python` est absente, utilisez `python3`.

### Projets et interface

La barre latérale donne accès aux pages **Sauvegardes**, **Environnement**, **Serveur MCP**, **Paramètres** et **Shop** du projet. Depuis l'accueil, vous pouvez rechercher un projet, ouvrir son dossier dans le gestionnaire de fichiers de l'OS, le déplacer avec le sélecteur natif ou l'envoyer à la corbeille après confirmation. Le déplacement actualise le registre des projets. Un dossier de même nom déjà présent à destination bloque l'opération. L'importation et l'ouverture d'un dossier utilisent aussi le sélecteur natif.

Les emplacements sont listés dans `<ATK_HOME>/projects.txt`, à raison d'un chemin absolu UTF-8 par ligne. Ce fichier contient des emplacements, pas des copies des sources. ATK détecte aussi les projets présents directement dans son dossier habituel. Les emplacements absents ou sur un disque déconnecté restent visibles comme indisponibles.

L'interface propose les thèmes clair et sombre, un journal d'activité repliable, des confirmations intégrées accessibles au clavier et une taille minimale de 820 × 650. Échap annule un dialogue intégré. Les composants visuels sont dans `interface/design.py`.

### Raccourci Bureau et déplacement d’ATK

Utilisez **Raccourci Bureau** dans la barre latérale pour créer un raccourci au format du système. Avec **Déplacer ATK**, choisissez une destination dans le sélecteur natif. ATK se ferme, déplace ensuite tout son dossier d’installation et actualise le raccourci qu’il a créé. Son environnement Python est recréé au prochain lancement, car les environnements virtuels contiennent des chemins absolus. Si des projets se trouvent dans l’installation, leurs emplacements enregistrés sont actualisés ; leurs fichiers et sauvegardes sont déplacés avec le dossier. La destination ne doit pas déjà contenir un dossier `ATK`.

### Sauvegardes

Les sauvegardes sont des archives ZIP du dossier `source/` du projet. Les exclusions comme `.venv`, `node_modules` et les caches sont réglables dans **Paramètres** ; une sauvegarde complète les ignore. Les liens symboliques sont signalés et omis. Une restauration crée d'abord une sauvegarde de sécurité et conserve les fichiers exclus ainsi que les liens existants.

Activez les **sauvegardes automatiques** dans les **Paramètres** du projet et choisissez un intervalle de 1 à 10 080 minutes. ATK les crée tant que le projet est ouvert et l'application en marche. Si une autre opération est en cours, la sauvegarde attend sa fin. Les archives créées apparaissent dans la liste et le journal d'activité.

### Shop

Le Shop installe certains fichiers de GitHub dans le dossier `source/` du projet actif :

- [QRNativeGen](https://github.com/LukeCOULON/native_qrcode_pygenerator) : installe `qrnativegen.py`. Exemple depuis `source/` : `python qrnativegen.py https://example.com --save qrcode.png`.
- [Web Deploy Kit](https://github.com/LukeCOULON/web_deploy_kit) : installe `deploy.py` et `web_deploy/`. Lancez `python deploy.py` depuis `source/`. Il nécessite Python avec Tkinter ; Caddy et cloudflared sont des programmes optionnels séparés pour certaines fonctions.

Utilisez **Voir sur GitHub** pour examiner un dépôt, **Installer** pour l'ajouter, **Annuler l'installation** pour interrompre le téléchargement et **Ouvrir source/** pour ouvrir le dossier du projet dans le gestionnaire de fichiers. Le Shop télécharge une révision fixée depuis la branche `main` sans nécessiter Git. Il ne lance pas les scripts et n'installe pas leurs dépendances. Les fichiers existants ne sont jamais écrasés ; un échec ou une annulation retire les fichiers ajoutés pendant la tentative. La révision, la date et les empreintes des fichiers sont conservées dans `ATK_core/shop/<outil>/manifest.json`, avec le README et la licence du dépôt s'ils existent. L'état installé est propre à chaque projet. La mise à jour et la désinstallation automatiques des outils du Shop ne sont pas encore proposées. Le catalogue est défini dans `core/shop.py`.

### Connecter un client MCP

1. Démarrez le serveur depuis **Serveur MCP** ou avec `serve`.
2. Copiez la configuration client dans ATK ou depuis `Mcp/client_config.json`. Elle utilise le format courant `mcpServers` ; certains clients demandent un autre format. Le client doit gérer HTTP Streamable et un en-tête `Authorization`.
3. Copiez les consignes de l'agent dans ATK ou depuis `Mcp/prompt.txt`.
4. Ouvrez le **guide MCP** à `http://127.0.0.1:<port>/` pour suivre les étapes de connexion. Le point d'accès MCP est `/mcp`.

`client_config.json` et `token.json` contiennent le jeton du projet. Gardez-les privés. La page du guide n'affiche pas le jeton ; `/mcp` exige une authentification Bearer.

### Sécurité

**ATK n'est pas un bac à sable.** Aux niveaux qui autorisent `run_python`, un agent peut exécuter du code avec vos droits système, notamment lire, modifier ou supprimer des fichiers sans passer par les confirmations d'ATK. Utilisez le niveau Lecture ou une machine virtuelle/un conteneur isolé pour du code non fiable. Le serveur écoute uniquement sur `127.0.0.1` et exige un jeton. Les opérations sensibles peuvent demander confirmation ; sans interface ni terminal interactif, elles sont refusées. Le masquage des secrets dans les sorties et journaux est un filtre au mieux.

### Mise à jour d'ATK

Utilisez **Mise à jour ATK** dans la barre latérale. ATK compare sa version locale à la version et à la révision de la branche `main` de [LukeCOULON/ATK_public](https://github.com/LukeCOULON/ATK_public), puis liste les fichiers qui changeraient avant de demander confirmation. L'outil remplace les fichiers du programme ; les projets, sauvegardes, environnements virtuels et données personnelles restent hors de son périmètre. Redémarrez ATK ensuite pour charger le nouveau code et les dépendances.

**Historique ATK** affiche les vingt dernières opérations. L'historique complet et la dernière révision installée sont conservés à côté du lanceur dans `.atk_updates/history.json` et `.atk_updates/state.json`. En cas d'échec pendant le remplacement, les fichiers déjà modifiés sont restaurés. Le dépôt GitHub doit être public ou accessible sans authentification depuis cette machine.

### Tests

```bash
.venv/bin/python -m pytest                  # Linux et macOS
.venv\Scripts\python.exe -m pytest          # Windows
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_interface.py -q
```

Les tests d'interface utilisent des projets temporaires et un moteur Qt sans écran. Le comportement natif des fenêtres doit aussi être vérifié sur macOS et Windows avant distribution. Les notes de version se trouvent dans `docs/ETAT_v0.1.md`.
