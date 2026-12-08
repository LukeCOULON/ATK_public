"""Vérification des chemins, détection des secrets et masquage."""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Iterator
from pathlib import Path


class SecurityError(Exception):
    """Accès refusé."""


SECRET_PATTERNS = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*",
    "id_ed25519*", ".netrc", ".pypirc", ".npmrc", "credentials*.json",
    "secrets.*", ".git-credentials",
)
SECRET_DIRS = {".ssh", ".aws", ".gnupg"}
# Dossiers ignorés par l'analyse (arborescence, recherche, statistiques).
NOISE_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    ".ruff_cache", ".mypy_cache",
}

_REDACTIONS = (
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1***"),
    (re.compile(
        r"""(?i)([\w-]*(?:token|secret|password|passwd|api[_-]?key)[\w-]*["']?\s*[=:]\s*["']?)"""
        r"""[^\s"',;]{4,}"""), r"\1***"),
    (re.compile(r"\b(?:sk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{12,}"), "***"),
    (re.compile(r"(://[^/\s:@]+:)[^/\s@]+@"), r"\1***@"),
)


def redact(text: str) -> str:
    """Masque les secrets reconnaissables (filtre au mieux, non exhaustif)."""
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def is_secret(relative: Path) -> bool:
    parts = [p.lower() for p in relative.parts]
    if any(p in SECRET_DIRS for p in parts):
        return True
    if parts[-2:] == [".git", "config"]:  # peut contenir des jetons d'accès
        return True
    return bool(parts) and any(fnmatch.fnmatch(parts[-1], p) for p in SECRET_PATTERNS)


def safe_path(root: Path, user_path: str, *, allow_secret: bool = False) -> Path:
    """Résout un chemin relatif à root et refuse toute sortie du projet."""
    root = root.resolve()
    if "\0" in user_path:
        raise SecurityError("Chemin invalide.")
    resolved = (root / user_path).resolve()  # suit les liens symboliques
    if not resolved.is_relative_to(root):
        raise SecurityError(f"Chemin hors du projet : {user_path}")
    if not allow_secret:
        relative = resolved.relative_to(root)
        if is_secret(relative) or is_secret(Path(user_path)):
            raise SecurityError(f"Fichier sensible, lecture refusée : {user_path}")
    return resolved


def iter_files(root: Path, skip_dirs: set[str] = NOISE_DIRS) -> Iterator[tuple[Path, Path]]:
    """Parcourt les fichiers (chemin absolu, relatif) sans suivre les liens."""
    for current, dirs, files in os.walk(root, followlinks=False):
        base = Path(current)
        dirs[:] = sorted(
            d for d in dirs if d not in skip_dirs and not is_link(base / d)
        )
        for name in sorted(files):
            path = base / name
            if not is_link(path) and path.is_file():
                yield path, path.relative_to(root)


def is_link(path: Path) -> bool:
    """Lien symbolique ou jonction Windows."""
    return path.is_symlink() or os.path.isjunction(path)
