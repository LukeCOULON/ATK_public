"""Mise à jour des fichiers de l'application ATK depuis GitHub."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from . import __version__
from .project import ProjectError, read_json, write_json

REPOSITORY = "LukeCOULON/ATK_public"
ROOT_FILES = {"ATK_launcher.py", "requirements.txt", "pyproject.toml", "README.md"}
CODE_DIRS = {"core", "interface", "atk_mcp", "testing"}
MAX_ARCHIVE = 30 * 1024 * 1024
MAX_EXPANDED = 80 * 1024 * 1024


def _get(url: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "ATK-Updater"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ProjectError("Dépôt GitHub introuvable ou inaccessible : " + REPOSITORY) from exc
        raise ProjectError(f"GitHub a répondu HTTP {exc.code}.") from exc
    except (OSError, urllib.error.URLError) as exc:
        raise ProjectError(f"Connexion à GitHub impossible : {exc}") from exc
    if len(data) > limit:
        raise ProjectError("Téléchargement trop volumineux.")
    return data


def _revision() -> str:
    try:
        data = json.loads(_get(f"https://api.github.com/repos/{REPOSITORY}/commits/main", 1_000_000))
        sha = data["sha"]
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("SHA invalide")
        return sha
    except (ValueError, KeyError, TypeError) as exc:
        raise ProjectError("Réponse GitHub invalide.") from exc


def _archive(sha: str) -> bytes:
    return _get(f"https://codeload.github.com/{REPOSITORY}/zip/{sha}", MAX_ARCHIVE)


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _files(archive: bytes) -> dict[str, bytes]:
    result = {}
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            if len(zipped.infolist()) > 5000:
                raise ProjectError("Archive trop volumineuse.")
            for info in zipped.infolist():
                parts = PurePosixPath(info.filename).parts
                if len(parts) < 2 or info.is_dir():
                    continue
                if any(part in ("", ".", "..") or "\\" in part or ":" in part for part in parts):
                    raise ProjectError("Chemin invalide dans l’archive.")
                mode = (info.external_attr >> 16) & 0o170000
                if mode not in (0, 0o100000, 0o040000):
                    raise ProjectError("Lien ou fichier spécial dans l’archive.")
                rel = PurePosixPath(*parts[1:])
                if not (str(rel) in ROOT_FILES or
                        (rel.parts[0] in CODE_DIRS and rel.suffix == ".py")):
                    continue
                if str(rel).casefold() in (name.casefold() for name in result):
                    raise ProjectError("Fichiers dupliqués dans l’archive.")
                total += info.file_size
                if total > MAX_EXPANDED:
                    raise ProjectError("Archive trop volumineuse.")
                result[str(rel)] = zipped.read(info)
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise ProjectError(f"Archive GitHub invalide : {exc}") from exc
    if not {"ATK_launcher.py", "requirements.txt", "core/__init__.py", "interface/dashboard.py"}.issubset(result):
        raise ProjectError("Le dépôt ne contient pas une installation ATK complète.")
    return result


def _version(files: dict[str, bytes]) -> str:
    match = re.search(rb'^__version__\s*=\s*["\']([^"\']+)["\']',
                      files["core/__init__.py"], re.MULTILINE)
    if not match:
        raise ProjectError("Version absente du dépôt.")
    return match.group(1).decode("ascii")


def _state_path(root: Path) -> Path:
    return root / ".atk_updates" / "state.json"


def history(root: Path) -> list[dict]:
    records = read_json(Path(root) / ".atk_updates" / "history.json", [])
    if not isinstance(records, list):
        raise ProjectError("Journal des mises à jour illisible.")
    return records


def check(root: Path) -> dict:
    """Télécharge une révision et compare son contenu à l'installation locale."""
    root = Path(root).resolve()
    sha = _revision()
    files = _files(_archive(sha))
    changes = []
    for name, content in files.items():
        local = root / name
        if local.is_symlink() or any(parent.is_symlink() for parent in local.parents if parent != root):
            raise ProjectError(f"Lien local non autorisé : {name}")
        if not local.is_file() or _hash(local.read_bytes()) != _hash(content):
            changes.append(name)
    state = read_json(_state_path(root), {})
    return {"sha": sha, "version": _version(files), "local_version": __version__,
            "previous_sha": state.get("sha"), "changes": changes, "files": files}


def apply(root: Path, preview: dict) -> dict:
    """Remplace les fichiers du programme avec retour arrière en cas d'erreur."""
    root = Path(root).resolve()
    files = preview["files"]
    changes = preview["changes"]
    state_dir = root / ".atk_updates"
    state_dir.mkdir(exist_ok=True)
    journal = state_dir / "history.json"
    previous_history = history(root)
    with tempfile.TemporaryDirectory(prefix=".atk-update-", dir=root) as temporary:
        staging = Path(temporary)
        changed = []
        try:
            for name in changes:
                target = root / name
                if target.is_symlink() or any(p.is_symlink() for p in target.parents if p != root):
                    raise ProjectError(f"Lien local non autorisé : {name}")
                expected = files[name]
                staged = staging / "new" / name
                staged.parent.mkdir(parents=True, exist_ok=True)
                staged.write_bytes(expected)
                old = staging / "old" / name
                if target.exists():
                    if not target.is_file():
                        raise ProjectError(f"Chemin local occupé : {name}")
                    old.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, old)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(staged, target)
                changed.append((target, old if old.is_file() else None))
            record = {"date": datetime.now(UTC).isoformat(),
                      "from_version": preview["local_version"], "to_version": preview["version"],
                      "from_sha": preview["previous_sha"], "to_sha": preview["sha"],
                      "files": changes}
            write_json(journal, [*previous_history, record])
            write_json(_state_path(root), {"sha": preview["sha"], "version": preview["version"]})
            return record
        except BaseException:
            for target, old in reversed(changed):
                if old is None:
                    target.unlink(missing_ok=True)
                else:
                    os.replace(old, target)
            raise
