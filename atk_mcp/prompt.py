"""Prompt de connexion et configuration client."""

from __future__ import annotations

from .permissions import LABELS


def build_prompt(project_name: str, url: str, level: str) -> str:
    return f"""Tu disposes d'un serveur MCP ATK pour interagir avec le projet.
Serveur : {url}
Projet : {project_name}
Niveau d'autorisation : {LABELS[level]}
Utilise les outils MCP disponibles pour analyser l'environnement,
exécuter les programmes, récupérer les erreurs et logs, tester les
fonctionnalités, mesurer les performances et vérifier les corrections.
Après chaque modification importante, effectue les tests pertinents.
Ne considère jamais une fonctionnalité comme opérationnelle sans vérification.
Respecte les autorisations ATK ; les actions sensibles sont confirmées par l'utilisateur.
Indique les tests réalisés, leurs résultats et les limitations rencontrées.
"""


def client_config(url: str, token: str) -> dict:
    """Format « mcpServers » courant ; à adapter selon le client."""
    return {"mcpServers": {"atk": {"type": "http", "url": url,
                                   "headers": {"Authorization": f"Bearer {token}"}}}}
