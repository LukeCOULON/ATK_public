"""Catalogue GitHub et installation des scripts dans les sources d'un projet."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import stat
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from .project import Cancelled, Project, ProjectError, read_json, write_json
from .security import is_link

MAX_DOWNLOAD = 20 * 1024 * 1024
MAX_EXPANDED = 50 * 1024 * 1024


@dataclass(frozen=True)
class ShopItem:
    id: str
    title: str
    repository: str
    description: str
    requirements: str
    roots: tuple[str, ...]
    required: tuple[str, ...]
    command: str

    @property
    def url(self):
        return f"https://github.com/{self.repository}"


CATALOG = (
    ShopItem(
        "native_qrcode_pygenerator", "QRNativeGen", "LukeCOULON/native_qrcode_pygenerator",
        "Générez des QR codes depuis un texte, une URL ou une IP, dans le terminal ou en PNG.",
        "Python 3.8+ · Aucune dépendance externe",
        ("qrnativegen.py",), ("qrnativegen.py",),
        "python qrnativegen.py https://example.com --save qrcode.png",
    ),
    ShopItem(
        "web_deploy_kit", "Web Deploy Kit", "LukeCOULON/web_deploy_kit",
        "Lancez une application Python et configurez son accès réseau avec une interface dédiée.",
        "Python 3.10+ avec Tkinter · Caddy et cloudflared selon les options utilisées",
        ("deploy.py", "web_deploy"), ("deploy.py", "web_deploy/__init__.py"),
        "python deploy.py",
    ),
)


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Installation annulée.")


def _download(url: str, limit: int, cancel) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "ATK-Shop", "Accept": "*/*"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = bytearray()
            while True:
                _check_cancel(cancel)
                chunk = response.read(min(65536, limit + 1 - len(data)))
                if not chunk:
                    return bytes(data)
                data.extend(chunk)
                if len(data) > limit:
                    raise ProjectError("Le téléchargement dépasse la taille autorisée.")
    except urllib.error.HTTPError as exc:
        detail = "Dépôt introuvable" if exc.code == 404 else "GitHub indisponible ou limite atteinte"
        raise ProjectError(f"{detail} (HTTP {exc.code}). Réessayez plus tard.") from exc
    except (OSError, urllib.error.URLError) as exc:
        raise ProjectError(f"Téléchargement impossible : {exc}") from exc


def _fetch(item: ShopItem, cancel):
    raw = _download(f"https://api.github.com/repos/{item.repository}/commits/main", 1_000_000, cancel)
    try:
        commit = json.loads(raw)["sha"]
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ValueError("commit invalide")
    except (ValueError, KeyError, TypeError) as exc:
        raise ProjectError("Réponse GitHub invalide.") from exc
    archive = _download(
        f"https://codeload.github.com/{item.repository}/zip/{commit}", MAX_DOWNLOAD, cancel
    )
    return commit, archive


def _checked_path(root: Path, relative: str) -> Path:
    """Refuse les liens, y compris les jonctions Windows, sur tout le chemin."""
    path = root
    if is_link(path) or not path.is_dir():
        raise ProjectError(f"Dossier absent ou lien non autorisé : {path}")
    for part in Path(relative).parts:
        path = path / part
        if is_link(path):
            raise ProjectError(f"Lien non autorisé : {path}")
    return path


def installation_status(project: Project, item: ShopItem) -> tuple[str, bool]:
    """Libellé et possibilité d'installer ; aucune requête réseau."""
    try:
        record = _checked_path(project.core, f"shop/{item.id}/manifest.json")
        manifest = read_json(record, None)
        targets = [_checked_path(project.source, name) for name in item.roots]
        if manifest is not None:
            if not isinstance(manifest, dict) or not isinstance(manifest.get("commit"), str):
                return "Suivi d’installation illisible", False
            if all(_checked_path(project.source, name).is_file() for name in item.required):
                return f"Installé · {manifest['commit'][:8]}", False
            if not any(path.exists() for path in targets):
                return "Fichiers retirés · réinstallation disponible", True
            return "Installation incomplète · fichiers à vérifier", False
        if any(path.exists() for path in targets):
            return "Fichiers déjà présents · conservés", False
        return "Disponible", True
    except (OSError, ProjectError):
        return "Emplacement inaccessible · fichiers à vérifier", False


def _unpack(archive: bytes, item: ShopItem, staging: Path, cancel):
    """Extrait uniquement les composants du catalogue et conserve leur documentation."""
    source = staging / "source"
    metadata = staging / "metadata"
    source.mkdir()
    metadata.mkdir()
    seen = set()
    roots = set()
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            if len(zipped.infolist()) > 5000:
                raise ProjectError("Archive contenant trop de fichiers.")
            for info in zipped.infolist():
                _check_cancel(cancel)
                parts = info.filename.rstrip("/").split("/")
                if any(
                    part in ("", ".", "..") or "\\" in part or ":" in part
                    or part.endswith((".", " "))
                    or re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", part)
                    for part in parts
                ):
                    raise ProjectError("Chemin non autorisé dans l’archive.")
                mode = stat.S_IFMT(info.external_attr >> 16)
                if mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ProjectError("Lien ou fichier spécial non autorisé dans l’archive.")
                roots.add(parts[0])
                total += info.file_size
                if total > MAX_EXPANDED or len(roots) > 1:
                    raise ProjectError("Archive trop volumineuse ou structure invalide.")
                if len(parts) < 2 or info.is_dir():
                    continue
                relative = PurePosixPath(*parts[1:])
                key = str(relative).casefold()
                if key in seen:
                    raise ProjectError("Chemins dupliqués dans l’archive.")
                seen.add(key)
                if parts[1] in item.roots:
                    destination = source / str(relative)
                elif len(parts) == 2 and parts[1].lower().startswith(("readme", "license", "copying")):
                    destination = metadata / parts[1]
                else:
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zipped.open(info) as incoming, destination.open("xb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
        if not all((source / name).is_file() for name in item.required):
            raise ProjectError("Le dépôt ne contient pas les fichiers attendus.")
    except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
        raise ProjectError(f"Archive inutilisable : {exc}") from exc
    return source, metadata


_install_lock = threading.Lock()


def install(project: Project, item: ShopItem, *, cancel=None) -> dict:
    """Installe une révision précise, sans exécution ni remplacement de sources existantes."""
    if item not in CATALOG:
        raise ProjectError("Ce dépôt ne fait pas partie du catalogue.")
    with _install_lock:
        _check_cancel(cancel)
        status, available = installation_status(project, item)
        if not available:
            raise ProjectError(status)
        commit, archive = _fetch(item, cancel)
        with tempfile.TemporaryDirectory(prefix=".shop-", dir=project.root) as temporary:
            source, metadata = _unpack(archive, item, Path(temporary), cancel)
            files = {
                str(path.relative_to(source).as_posix()): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in source.rglob("*") if path.is_file()
            }
            manifest = {
                "repository": item.url, "commit": commit,
                "installed_at": datetime.now(UTC).isoformat(), "files": files,
            }
            write_json(metadata / "manifest.json", manifest)
            record_dir = _checked_path(project.core, f"shop/{item.id}")
            record_dir.parent.mkdir(exist_ok=True)
            installed = []
            previous_record = None
            try:
                for name in item.roots:
                    _check_cancel(cancel)
                    target = _checked_path(project.source, name)
                    if target.exists():
                        raise ProjectError(f"Fichier déjà présent, conservé : {name}")
                    # Exclusive creation protects existing content even if it appeared mid-download.
                    if (source / name).is_dir():
                        target.mkdir()
                        installed.append(target)
                        shutil.copytree(source / name, target, dirs_exist_ok=True)
                    else:
                        with target.open("xb") as outgoing:
                            installed.append(target)
                            with (source / name).open("rb") as incoming:
                                shutil.copyfileobj(incoming, outgoing)
                _check_cancel(cancel)
                if record_dir.exists():
                    previous_record = Path(temporary) / "previous-record"
                    record_dir.rename(previous_record)
                metadata.rename(record_dir)
            except BaseException:
                for target in reversed(installed):
                    if target.is_dir():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                if previous_record is not None:
                    previous_record.rename(record_dir)
                raise
            return manifest
