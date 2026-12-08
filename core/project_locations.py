"""Plain UTF-8 project locations, independent of Qt and project contents.

One absolute path per line. Append-only writes retain offline disks and avoid
losing entries when several application instances add projects simultaneously.
"""

from __future__ import annotations

import os
from pathlib import Path

from .project import atk_home, list_projects


def locations_file() -> Path:
    return atk_home() / "projects.txt"


def _key(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def read_locations() -> list[Path]:
    try:
        lines = locations_file().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    paths = {}
    for line in lines:
        if not line or "\0" in line:
            continue
        path = Path(line).expanduser()
        if path.is_absolute():
            paths.setdefault(_key(path), path)
    return list(paths.values())


def remember_locations(paths: list[Path]) -> None:
    known = {_key(path) for path in read_locations()}
    additions = []
    for path in paths:
        absolute = path.expanduser().absolute()
        value = str(absolute)
        if any(c in value for c in ("\n", "\r", "\0")):
            raise ValueError("Ce chemin ne peut pas être enregistré dans un fichier de lignes.")
        if _key(absolute) not in known:
            additions.append(value)
            known.add(_key(absolute))
    if not additions:
        return
    target = locations_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    # A leading newline also handles a manually edited file with no final newline.
    with target.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write("\n" + "\n".join(additions) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def discover_locations() -> list[Path]:
    """Merge direct children of ATK_HOME with saved paths, without opening projects."""
    paths = {_key(path): path for path in read_locations()}
    for name in list_projects():
        path = (atk_home() / name).absolute()
        paths.setdefault(_key(path), path)
    return sorted(paths.values(), key=lambda path: (path.name.casefold(), str(path)))


def _write_locations(paths: list[Path]) -> None:
    """Réécrit le registre après une opération explicite de gestion de projet."""
    target = locations_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                     prefix=".projects-", delete=False) as stream:
        temporary = Path(stream.name)
        for path in paths:
            stream.write(str(path) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)


def forget_location(path: Path) -> None:
    _write_locations([p for p in read_locations() if _key(p) != _key(path)])


def replace_location(old: Path, new: Path) -> None:
    paths = [p for p in read_locations() if _key(p) != _key(old) and _key(p) != _key(new)]
    paths.append(new)
    _write_locations(paths)
