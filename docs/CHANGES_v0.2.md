# ATK 0.2.0 — extension partielle
- 11 outils web Playwright (Chromium, pages locales, session dédiée).
- Couverture pytest-cov (à installer dans le venv du projet), benchmark, GPU NVIDIA via NVML.
- Configuration Venv + requirements en un bouton avec confirmation.
- Lecture par défaut pour les nouveaux projets, confirmation supplémentaire pour les exécutions, masquage des secrets dans read_file et suppression des arguments des logs MCP.
- Installation navigateur : python -m playwright install chromium.
- Restent à faire : automatisation graphique native (8 outils), isolation système, rotation des jetons, suivi persistant, packaging, tests Windows et tests MCP/GUI/Playwright réels. Le filtrage de secrets et les restrictions navigateur ne constituent pas une isolation système. Utiliser uniquement des projets et serveurs locaux de confiance. Les anciennes configurations conservent leurs permissions.
