# État de la v0.1

## Vérifié (Linux, Python 3.13, MCP SDK 2.3.0)
- 21 tests automatisés : projets, importation, sauvegarde et restauration, chemins et secrets,
  serveur MCP réel avec client MCP (authentification, niveaux, exécution, pytest, confirmation).

## Non vérifié
- **Interface PySide6 : jamais affichée.** PySide6 n'était pas disponible. Seul l'enchaînement
  des actions principales a été exécuté avec une imitation de Qt, qui ne valide ni les appels
  Qt ni la mise en page.
- Windows (dossier Documents, `Scripts/python.exe`, arrêt des processus, jonctions).
- Installation réelle de paquets avec pip (pas d'accès réseau).
- Connexion depuis un agent IA précis.
- Packaging PyInstaller (non préparé).

## Outils MCP : 43 sur 65
Reportés :
- Tests web Playwright (11).
- Tests graphiques (8).
- `get_coverage`, `benchmark`, `get_gpu_usage` (3).

## Autres limites
- Pas de surveillance des fichiers (watchdog) ; historique en JSON.
- Sessions MCP non affichées : seulement l'historique des requêtes.
- Les processus sont connus pendant la durée du serveur seulement. Un enfant détaché peut
  survivre à son parent.
- `check_syntax` utilise la grammaire du Python qui exécute ATK, pas celle du venv.
- Les lignes de requirements.txt avec URL ou options pip ne sont pas vérifiées.
