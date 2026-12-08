# ATK — ARLU Dev Tools Kits

## 1. Présentation

Application de bureau Python compatible Windows et Linux, complémentaire aux éditeurs de code et aux agents IA. Trois modules principaux : sauvegardes ZIP, environnements virtuels et dépendances, serveur MCP de développement et de test.

## 2. Gestion des projets

- Créer un projet vide, importer un projet existant ou rouvrir un projet ATK.
- Détecter le véritable dossier Documents du système.
- Vérifier le nom, l'espace disque et empêcher tout écrasement.
- Créer automatiquement les dossiers suivants :

```text
Documents/ATK/<nomprojet>/
├── source/
├── Backup/
├── Mcp/
└── ATK_core/
```

### 2.1. source/
Code, ressources, documentation, requirements.txt, configuration et .venv du projet.

### 2.2. Backup/
Archives ZIP horodatées du dossier source/.

### 2.3. Mcp/
Configuration MCP, prompt de connexion, journaux et éventuellement scripts de lancement du serveur.

### 2.4. ATK_core/
Métadonnées propres au projet : project.json, settings.json, history.json, logs/, cache/, reports/. Le moteur ATK reste dans son dossier d'installation (proposition).

### 2.5. Importation
- Sélectionner un dossier existant et proposer son nom, modifiable.
- Copier son contenu dans source/ sans modifier ni supprimer l'original.
- Conserver les fichiers cachés, notamment .git.
- Afficher la taille, la progression, permettre l'annulation et vérifier la copie.
- Proposer des exclusions de caches et dépendances volumineuses ; recréer le .venv plutôt que le copier.
- Détecter requirements.txt et proposer la configuration Python.
- Toutes les opérations ultérieures portent sur la copie ATK.

## 3. Module Backup

- Bouton Enregistrer : créer une archive ZIP de source/.
- Nom automatique : YYYY-MM-DD_HH-MM-SS.zip ; éviter les collisions.
- Conserver et afficher l'historique des sauvegardes.
- Vérifier l'intégrité des archives.
- Restaurer une version après confirmation, comparer et supprimer les anciennes archives.
- Exclusions configurables (.venv, node_modules, caches) ; sauvegarde complète possible.
- Ne jamais inclure Backup/ dans les archives.
- Afficher la progression et les erreurs ; ne pas présenter une archive incomplète comme valide.

## 4. Module Venv et dépendances

- Détecter les installations et versions Python.
- Détecter source/requirements.txt.
- Créer automatiquement source/.venv et installer les dépendances après validation.
- Utiliser l'interpréteur du Venv : Scripts/python.exe sous Windows, bin/python sous Linux.
- Afficher la progression, les sorties et les erreurs pip.
- Lister les dépendances, détecter les manquantes et les conflits.
- Mettre à jour, réparer ou recréer le Venv.
- Générer requirements.txt.

## 5. Serveur MCP

### 5.1. Gestion et connexion
- Démarrer et arrêter depuis l'interface.
- Choisir automatiquement un port libre ou permettre sa personnalisation.
- Écouter localement par défaut (127.0.0.1).
- Afficher état, adresse, sessions observables et historique des requêtes.
- Générer un prompt et une configuration MCP adaptés à l'agent.
- Un prompt seul ne suffit pas : le client doit supporter MCP et le transport choisi (HTTP Streamable proposé).

### 5.2. Analyse du projet

| Outil MCP | Fonction |
|---|---|
| `get_project_info` | Informations générales |
| `get_file_tree` | Arborescence |
| `read_file` | Lecture de fichier |
| `search_files` | Recherche de fichiers |
| `search_code` | Recherche dans le code |
| `get_file_changes` | Modifications |
| `get_project_stats` | Statistiques |
| `get_environment` | Environnement |

### 5.3. Exécution des programmes

| Outil MCP | Fonction |
|---|---|
| `run_python` | Exécuter Python |
| `start_application` | Démarrer |
| `stop_application` | Arrêter |
| `restart_application` | Redémarrer |
| `get_processes` | Processus du projet |
| `get_exit_code` | Code de sortie |
| `get_output` | Sorties |

### 5.4. Erreurs et journaux

| Outil MCP | Fonction |
|---|---|
| `get_errors` | Erreurs |
| `get_warnings` | Avertissements |
| `get_traceback` | Trace complète |
| `get_console` | Console |
| `get_logs` | Journaux |
| `get_error_history` | Historique |

Chaque erreur peut contenir type, message, date, fichier, ligne et trace.

### 5.5. Tests web avec Playwright

| Outil MCP | Fonction |
|---|---|
| `open_page` | Ouvrir une page |
| `take_screenshot` | Capture |
| `click_element` | Cliquer |
| `fill_input` | Remplir un champ |
| `scroll_page` | Défiler |
| `get_dom` | Structure HTML |
| `get_browser_errors` | Erreurs JavaScript |
| `get_network_errors` | Erreurs réseau |
| `test_responsive` | Résolutions |
| `get_performance` | Performances |
| `reload_page` | Actualiser |

### 5.6. Tests graphiques

| Outil MCP | Fonction |
|---|---|
| `capture_window` | Capture de fenêtre |
| `get_window_info` | Dimensions |
| `click_position` | Clic |
| `type_text` | Saisie |
| `press_key` | Touche |
| `resize_window` | Redimensionnement |
| `get_ui_elements` | Éléments graphiques |
| `check_responsiveness` | Détection de blocage |

Compatibilité variable selon le framework et le système ; Wayland impose des restrictions et autorisations spécifiques.

### 5.7. Environnement Python

| Outil MCP | Fonction |
|---|---|
| `get_python_version` | Version |
| `get_venv_status` | État |
| `create_venv` | Création |
| `list_dependencies` | Liste |
| `install_dependencies` | Installation |
| `check_dependencies` | Vérification |
| `check_conflicts` | Conflits |
| `generate_requirements` | Génération requirements.txt |

### 5.8. Tests et qualité

| Outil MCP | Fonction |
|---|---|
| `run_tests` | Exécuter les tests |
| `get_test_results` | Résultats |
| `check_syntax` | Syntaxe |
| `lint_code` | Qualité |
| `get_coverage` | Couverture |
| `benchmark` | Performances |

### 5.9. Sauvegardes

| Outil MCP | Fonction |
|---|---|
| `create_backup` | Créer |
| `list_backups` | Lister |
| `compare_backups` | Comparer |
| `get_backup_info` | Informations |
| `restore_backup` | Restaurer après confirmation |

### 5.10. Ressources système

| Outil MCP | Fonction |
|---|---|
| `get_cpu_usage` | CPU |
| `get_ram_usage` | RAM |
| `get_gpu_usage` | GPU si disponible |
| `get_disk_usage` | Stockage |
| `get_used_ports` | Ports |
| `get_execution_time` | Durée |

Total : 65 outils MCP proposés.

### 5.11. Cycle de développement
1. L'agent modifie le code via son environnement de développement.
2. Il lance le programme avec ATK MCP.
3. Il réalise les tests pertinents.
4. Il récupère erreurs et résultats.
5. Il corrige et recommence si nécessaire.
6. Il valide les résultats et crée une sauvegarde.

### 5.12. Sécurité et autorisations

| Action | Lecture | Développement | Avancé |
|---|---|---|---|
| Lecture fichiers, erreurs, surveillance | Oui | Oui | Oui |
| Tests, lancement, tests graphiques | Non | Oui | Oui |
| Création de sauvegardes | Non | Oui | Oui |
| Installation de dépendances | Non | Non | Oui, avec validation |
| Restauration | Non | Non | Confirmation |

- Authentifier les connexions et limiter les outils au projet autorisé.
- Vérifier les chemins résolus, empêcher les traversées de répertoires et les liens sortant du projet.
- Ne pas exposer les secrets, jetons et données sensibles dans les logs.
- Limiter les processus, délais et sorties ; journaliser les opérations.
- Exécuter uniquement du code de confiance ou utiliser une isolation adaptée : un Venv et une vérification des chemins ne constituent pas un bac à sable.
- Limiter les interactions graphiques aux fenêtres et sessions de test autorisées.

### 5.13. Prompt automatique (exemple)

```text
Tu disposes d'un serveur MCP ATK pour interagir avec le projet.
Serveur : http://127.0.0.1:8765/mcp
Projet : MonProjet
Utilise les outils MCP disponibles pour analyser l'environnement,
exécuter les programmes, récupérer les erreurs et logs, tester les
fonctionnalités et interfaces, mesurer les performances et vérifier les corrections.
Après chaque modification importante, effectue les tests pertinents.
Ne considère jamais une fonctionnalité comme opérationnelle sans vérification.
Respecte les autorisations ATK et demande confirmation avant toute action sensible.
Indique les tests réalisés, leurs résultats et les limitations rencontrées.
```

L'adresse, le port et le nom du projet seront générés dynamiquement. La configuration client et l'authentification seront traitées séparément.

## 6. Interface graphique

### Accueil
- Créer un projet.
- Importer un projet.
- Ouvrir un projet ATK existant.
- Nom, emplacement et aperçu de l'arborescence.

### Tableau de bord
- Nom et chemin du projet actif.
- Backup : dernière sauvegarde, Enregistrer, historique et restauration.
- Environnement : version Python, état Venv, synchronisation des dépendances.
- MCP : état, port, démarrage/arrêt, copie du prompt et configuration.
- Console : opérations, erreurs et progression en temps réel.
- Paramètres : exclusions, permissions, port et préférences.
- Opérations longues en arrière-plan pour conserver une interface réactive.

## 7. Technologies proposées

| Fonction | Technologie |
|---|---|
| Langage | Python |
| Interface | PySide6 |
| ZIP | zipfile |
| Venv | venv |
| Dépendances | pip |
| MCP | SDK Python MCP |
| Tests web | Playwright |
| Tests Python | pytest |
| Processus | subprocess |
| Surveillance fichiers | watchdog |
| Configuration | JSON |
| Historique | SQLite (ou JSON pour une première version) |
| Distribution | PyInstaller, compilation séparée par OS |

## 8. Architecture proposée de l'application ATK

```text
ATK-app/
├── ATK_launcher.py
├── requirements.txt
├── README.md
├── core/
│   ├── backup.py
│   ├── environment.py
│   ├── dependencies.py
│   ├── project.py
│   └── security.py
├── atk_mcp/
│   ├── server.py
│   ├── tools.py
│   ├── permissions.py
│   └── prompt.py
├── testing/
│   ├── python_tests.py
│   ├── web_tests.py
│   └── app_tests.py
├── interface/
│   ├── dashboard.py
│   ├── backup.py
│   ├── environment.py
│   ├── mcp.py
│   └── settings.py
├── assets/
├── config/
├── logs/
├── tests/
└── docs/
```

Le module interne est nommé atk_mcp pour éviter un conflit avec le SDK mcp. Cette arborescence est distincte de celle des projets utilisateur.

## 9. Évolutions facultatives

Auto Backup, Diff Viewer, Error Tracker, Port Manager, Project Launcher, Git Manager, Project Scanner, Dependency Checker, Prompt Builder, Resource Monitor.

## 10. Périmètre et validation

Les trois modules principaux et l'arborescence des projets sont définis par l'utilisateur. Les technologies, détails d'interface, outils MCP, permissions et évolutions sont des propositions à valider. Aucun outil n'est encore implémenté ou testé. La compatibilité des clients MCP, des tests graphiques Windows/Linux et des restrictions Wayland devra être vérifiée.
