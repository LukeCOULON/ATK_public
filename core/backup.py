"""Sauvegardes ZIP du dossier source/ : création, vérification, comparaison, restauration."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import threading
import uuid
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

from .project import (
    Cancelled,
    Progress,
    Project,
    ProjectError,
    excluded,
    file_hash,
    remove_tree,
)
from .security import is_link

_NAME = re.compile(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(_\d+)?\.zip")
_lock = threading.RLock()


def _entries(source: Path, patterns: list[str]):
    """(chemin, relatif, ignoré_car_lien). Les erreurs de lecture sont fatales."""
    def fail(exc: OSError):
        raise ProjectError(f"Lecture impossible : {exc.filename}")

    for current, dirs, files in os.walk(source, followlinks=False, onerror=fail):
        base = Path(current)
        dirs.sort()
        keep = []
        for name in dirs:
            path = base / name
            relative = path.relative_to(source)
            if excluded(relative, patterns):
                continue
            if is_link(path):
                yield path, relative, True
            else:
                keep.append(name)
                yield path, relative, False
        dirs[:] = keep
        for name in sorted(files):
            path = base / name
            relative = path.relative_to(source)
            if not excluded(relative, patterns):
                yield path, relative, is_link(path) or not path.is_file()


def create_backup(project: Project, *, full: bool = False, progress: Progress | None = None,
                  cancel: threading.Event | None = None) -> dict:
    with _lock:
        patterns = [] if full else project.settings()["exclusions"]
        entries = list(_entries(project.source, patterns))
        skipped = [rel.as_posix() for _, rel, link in entries if link]
        entries = [(p, rel) for p, rel, link in entries if not link]
        size = sum(p.stat().st_size for p, _ in entries if p.is_file())
        project.backups.mkdir(exist_ok=True)
        if shutil.disk_usage(project.backups).free < size + 10_000_000:
            raise ProjectError("Espace disque insuffisant pour la sauvegarde.")
        temp = project.backups / f".{uuid.uuid4().hex}.partial"
        try:
            with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
                for index, (path, relative) in enumerate(entries, 1):
                    if cancel and cancel.is_set():
                        raise Cancelled("Sauvegarde annulée.")
                    zf.write(path, relative.as_posix())
                    if progress:
                        progress(index, len(entries), relative.as_posix())
            _verify(temp)
            stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            final, counter = project.backups / f"{stamp}.zip", 2
            while final.exists():
                final, counter = project.backups / f"{stamp}_{counter}.zip", counter + 1
            os.replace(temp, final)
        finally:
            temp.unlink(missing_ok=True)
        project.log("backup", final.name)
        return {"name": final.name, "size": final.stat().st_size, "entries": len(entries),
                "full": full, "skipped_links": skipped}


def _verify(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
    except Exception as exc:  # archive corrompue : plusieurs types possibles
        raise ProjectError(f"Archive invalide : {path.name} ({exc})") from exc
    if bad:
        raise ProjectError(f"Archive corrompue : {bad}")


def backup_path(project: Project, name: str) -> Path:
    path = project.backups / name
    if not _NAME.fullmatch(name) or not path.is_file() or is_link(path):
        raise ProjectError(f"Sauvegarde introuvable : {name}")
    return path


def verify_backup(project: Project, name: str) -> None:
    _verify(backup_path(project, name))


def list_backups(project: Project) -> list[dict]:
    """Liste, de la plus récente à la plus ancienne."""
    found = [p for p in project.backups.glob("*.zip") if _NAME.fullmatch(p.name)]

    def order(path: Path):
        parts = path.stem.split("_")
        return parts[0], parts[1], int(parts[2]) if len(parts) > 2 else 1

    return [{"name": p.name, "size": p.stat().st_size} for p in sorted(found, key=order,
                                                                       reverse=True)]


def backup_info(project: Project, name: str) -> dict:
    path = backup_path(project, name)
    _verify(path)
    with zipfile.ZipFile(path) as zf:
        files = [i for i in zf.infolist() if not i.is_dir()]
    return {"name": name, "size": path.stat().st_size, "files": len(files),
            "uncompressed_size": sum(i.file_size for i in files), "valid": True}


def _hashes(project: Project, name: str | None) -> dict[str, str]:
    """Empreintes d'une archive, ou de source/ si name est None."""
    if name is None:
        patterns = project.settings()["exclusions"]
        return {rel.as_posix(): file_hash(p) for p, rel, link in
                _entries(project.source, patterns) if not link and p.is_file()}
    result = {}
    with zipfile.ZipFile(backup_path(project, name)) as zf:
        for info in zf.infolist():
            if not info.is_dir():
                with zf.open(info) as handle:
                    result[info.filename] = hashlib.file_digest(handle, "sha256").hexdigest()
    return result


def compare_backups(project: Project, old: str, new: str | None = None) -> dict:
    """Compare une archive à une autre, ou à l'état actuel de source/."""
    before, after = _hashes(project, old), _hashes(project, new)
    if new is None:
        # Ne pas signaler comme supprimés les fichiers exclus (sauvegarde complète).
        patterns = project.settings()["exclusions"]
        before = {k: v for k, v in before.items() if not excluded(Path(k), patterns)}
    return {"added": sorted(after.keys() - before.keys()),
            "removed": sorted(before.keys() - after.keys()),
            "modified": sorted(k for k in before.keys() & after.keys() if before[k] != after[k])}


def delete_backup(project: Project, name: str) -> None:
    with _lock:
        backup_path(project, name).unlink()
        project.log("delete_backup", name)


def _extract(archive: Path, target: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            posix, windows = PurePosixPath(info.filename), PureWindowsPath(info.filename)
            if posix.is_absolute() or windows.anchor or ".." in windows.parts:
                raise ProjectError(f"Chemin dangereux dans l'archive : {info.filename}")
            extracted = Path(zf.extract(info, target))
            mode = info.external_attr >> 16
            if os.name == "posix" and mode and not info.is_dir():
                extracted.chmod(stat.S_IMODE(mode) | stat.S_IRUSR | stat.S_IWUSR)


def restore_backup(project: Project, name: str) -> dict:
    """Remplace source/ par l'archive. La confirmation incombe à l'appelant.

    Une sauvegarde de sécurité est créée avant. Les éléments exclus des
    sauvegardes (.venv, node_modules…) et absents de l'archive sont conservés.
    """
    with _lock:
        archive = backup_path(project, name)
        _verify(archive)
        safety = create_backup(project)["name"]
        staging = project.root / f".restore-{uuid.uuid4().hex}"
        old = project.root / f".old-{uuid.uuid4().hex}"
        try:
            staging.mkdir()
            _extract(archive, staging)
            try:
                os.rename(project.source, old)
            except OSError as exc:
                raise ProjectError(
                    "source/ est utilisé par un programme : arrêtez-le puis réessayez.") from exc
            try:
                os.rename(staging, project.source)
            except OSError:
                os.rename(old, project.source)
                raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        patterns = project.settings()["exclusions"]
        kept_back = True
        for current, dirs, files in os.walk(old, followlinks=False):
            for item in list(dirs) + files:
                path = Path(current) / item
                relative = path.relative_to(old)
                target = project.source / relative
                # Les liens ne sont jamais archivés : on les conserve aussi.
                if (excluded(relative, patterns) or is_link(path)) and not os.path.lexists(target):
                    try:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        os.rename(path, target)
                    except OSError:
                        kept_back = False
                    if item in dirs:
                        dirs.remove(item)
        if kept_back:
            kept_back = remove_tree(old)
        project.log("restore", name)
        return {"restored": name, "safety_backup": safety,
                "leftover": None if kept_back else str(old)}
