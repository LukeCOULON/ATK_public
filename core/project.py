"""Création, importation et ouverture des projets ATK."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import __version__
from .security import is_link

Progress = Callable[[int, int, str], None]

DEFAULT_EXCLUSIONS = [
    ".venv", "venv", "node_modules", "__pycache__", "*.pyc", ".pytest_cache",
    ".ruff_cache", ".mypy_cache",
]
DEFAULT_SETTINGS = {"permission": "read", "port": 8765, "exclusions": DEFAULT_EXCLUSIONS,
                    "auto_backup": False, "auto_backup_minutes": 60}
_RESERVED = {"con", "prn", "aux", "nul", *(f"{p}{i}" for p in ("com", "lpt") for i in range(10))}


class ProjectError(Exception):
    """Erreur attendue, affichable à l'utilisateur."""


class Cancelled(ProjectError):
    """Opération annulée."""


def documents_dir() -> Path:
    """Véritable dossier Documents du système (redirections comprises)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("d", ctypes.c_ubyte * 16)]

        folder = GUID((ctypes.c_ubyte * 16).from_buffer_copy(
            uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le))
        result = ctypes.c_wchar_p()
        get_path = ctypes.windll.shell32.SHGetKnownFolderPath
        get_path.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE,
                             ctypes.POINTER(ctypes.c_wchar_p)]
        if get_path(ctypes.byref(folder), 0, None, ctypes.byref(result)) == 0:
            path = Path(result.value)
            ctypes.windll.ole32.CoTaskMemFree(result)
            return path
    else:
        try:
            out = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True,
                                 text=True, timeout=5).stdout.strip()
            if out and Path(out) != Path.home():
                return Path(out)
        except (OSError, subprocess.SubprocessError):
            pass
        config = Path.home() / ".config" / "user-dirs.dirs"
        if config.is_file():
            match = re.search(r'^XDG_DOCUMENTS_DIR="(.+)"', config.read_text(errors="ignore"), re.M)
            if match:
                path = Path(match.group(1).replace("$HOME", str(Path.home())))
                if path != Path.home():
                    return path
    return Path.home() / "Documents"


def atk_home() -> Path:
    """Dossier des projets ; ATK_HOME permet de le déplacer."""
    override = os.environ.get("ATK_HOME")
    return Path(override) if override else documents_dir() / "ATK"


def validate_name(name: str) -> str:
    name = name.strip()
    if not re.fullmatch(r"[\w][\w .-]{0,63}", name) or name.endswith("."):
        raise ProjectError("Nom invalide : 1 à 64 lettres, chiffres, espaces, « . _ - ».")
    if name.split(".")[0].strip().lower() in _RESERVED:
        raise ProjectError(f"« {name} » est un nom réservé par Windows.")
    return name


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        raise ProjectError(f"Fichier illisible : {path} ({exc})") from exc


def write_json(path: Path, data, *, private: bool = False) -> None:
    """Écriture atomique."""
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if private else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    os.replace(temp, path)


_history_lock = threading.Lock()


def remove_tree(path: Path) -> bool:
    """Supprime un dossier, fichiers en lecture seule compris (.git sous Windows)."""
    def retry(function, failed, _exc):
        try:
            os.chmod(failed, stat.S_IWRITE | stat.S_IREAD)
            function(failed)
        except OSError:
            pass

    shutil.rmtree(path, onexc=retry)
    return not os.path.lexists(path)


@dataclass(frozen=True)
class Project:
    root: Path

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def source(self) -> Path:
        return self.root / "source"

    @property
    def backups(self) -> Path:
        return self.root / "Backup"

    @property
    def mcp(self) -> Path:
        return self.root / "Mcp"

    @property
    def core(self) -> Path:
        return self.root / "ATK_core"

    def settings(self) -> dict:
        return {**DEFAULT_SETTINGS, **read_json(self.core / "settings.json", {})}

    def save_settings(self, **changes) -> None:
        write_json(self.core / "settings.json", {**self.settings(), **changes})

    def log(self, action: str, detail: str = "") -> None:
        with _history_lock:
            history = read_json(self.core / "history.json", [])
            history.append({"date": datetime.now().isoformat(timespec="seconds"),
                            "action": action, "detail": detail})
            write_json(self.core / "history.json", history[-1000:])


def _scaffold(root: Path, name: str, origin: str | None) -> None:
    for folder in ("source", "Backup", "Mcp", "ATK_core/logs", "ATK_core/cache",
                   "ATK_core/reports"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    core = root / "ATK_core"
    write_json(core / "project.json", {
        "name": name, "atk_version": __version__, "imported_from": origin,
        "created": datetime.now().isoformat(timespec="seconds")})
    write_json(core / "settings.json", DEFAULT_SETTINGS)
    write_json(core / "history.json", [])


def create_project(name: str, home: Path | None = None) -> Project:
    name = validate_name(name)
    home = home or atk_home()
    home.mkdir(parents=True, exist_ok=True)
    root = home / name
    if any(p.name.lower() == name.lower() for p in home.iterdir()):
        raise ProjectError(f"Un projet ou dossier « {name} » existe déjà.")
    root.mkdir()
    _scaffold(root, name, None)
    return Project(root)


def open_project(path_or_name: str | Path, home: Path | None = None) -> Project:
    path = Path(path_or_name)
    if not (path / "ATK_core" / "project.json").is_file():
        path = (home or atk_home()) / path_or_name
    if not (path / "ATK_core" / "project.json").is_file():
        raise ProjectError(f"Aucun projet ATK trouvé : {path_or_name}")
    project = Project(path.resolve())
    for folder in (project.source, project.backups, project.mcp):
        if is_link(folder):
            raise ProjectError(f"Projet refusé : {folder.name} est un lien.")
        folder.mkdir(exist_ok=True)
    return project


def list_projects(home: Path | None = None) -> list[str]:
    home = home or atk_home()
    if not home.is_dir():
        return []
    return sorted(p.name for p in home.iterdir() if (p / "ATK_core" / "project.json").is_file())


def excluded(relative: Path, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(part, pattern) for part in relative.parts for pattern in patterns)


def scan_import(folder: Path, exclusions: list[str]) -> tuple[list[Path], list[str], int]:
    """Retourne (entrées à copier, liens ignorés, taille totale)."""
    entries: list[Path] = []
    skipped: list[str] = []
    total = 0
    resolved = folder.resolve()

    def fail(exc: OSError):
        raise ProjectError(f"Lecture impossible : {exc.filename}")

    for current, dirs, files in os.walk(folder, followlinks=False, onerror=fail):
        base = Path(current)
        for name in sorted(dirs + files):
            path = base / name
            relative = path.relative_to(folder)
            if excluded(relative, exclusions):
                continue
            if is_link(path):
                # Seuls les liens relatifs restant dans le dossier sont conservés.
                keep = (path.is_symlink() and not os.path.isabs(os.readlink(path))
                        and path.resolve().is_relative_to(resolved))
                if keep:
                    entries.append(relative)
                else:
                    skipped.append(relative.as_posix())
            elif path.is_dir() or path.is_file():
                entries.append(relative)
                if path.is_file():
                    total += path.stat().st_size
            else:
                skipped.append(relative.as_posix())
        dirs[:] = [d for d in dirs if not is_link(base / d)
                   and not excluded((base / d).relative_to(folder), exclusions)]
    return entries, skipped, total


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def import_project(folder: str | Path, name: str | None = None, *, home: Path | None = None,
                   exclusions: list[str] | None = None, progress: Progress | None = None,
                   cancel: threading.Event | None = None) -> tuple[Project, list[str]]:
    """Copie un dossier dans un nouveau projet. L'original n'est jamais modifié."""
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise ProjectError(f"Dossier introuvable : {folder}")
    name = validate_name(name or folder.name)
    home = (home or atk_home()).resolve()
    if home.is_relative_to(folder) or folder.is_relative_to(home / name):
        raise ProjectError("Le dossier importé et le dossier ATK ne doivent pas se contenir.")
    patterns = DEFAULT_EXCLUSIONS if exclusions is None else exclusions
    entries, skipped, total = scan_import(folder, patterns)
    home.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(home).free < total * 1.05 + 10_000_000:
        raise ProjectError("Espace disque insuffisant.")
    project = create_project(name, home)
    try:
        done = 0
        for relative in entries:
            if cancel and cancel.is_set():
                raise Cancelled("Importation annulée.")
            origin, target = folder / relative, project.source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if origin.is_symlink():
                try:
                    os.symlink(os.readlink(origin), target, origin.is_dir())
                except OSError:
                    skipped.append(relative.as_posix())
            elif origin.is_dir():
                target.mkdir(exist_ok=True)
            else:
                shutil.copy2(origin, target)
                if file_hash(origin) != file_hash(target):
                    raise ProjectError(f"Copie incorrecte : {relative}")
                done += target.stat().st_size
            if progress:
                progress(done, total, relative.as_posix())
        write_json(project.core / "project.json", {
            **read_json(project.core / "project.json", {}), "imported_from": str(folder)})
        project.log("import", str(folder))
    except BaseException:
        remove_tree(project.root)  # créé par cet appel
        raise
    return project, skipped
