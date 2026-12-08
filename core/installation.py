"""Raccourci bureau et déplacement de l'installation ATK."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .project import ProjectError, write_json
from .project_locations import _write_locations, read_locations

STATE = ".atk_install.json"


def _quoted(value: str) -> str:
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def create_shortcut(root: Path, desktop: Path, python: Path | None = None) -> Path:
    """Crée un lanceur natif pour la plateforme courante."""
    root, desktop = Path(root).resolve(), Path(desktop)
    launcher = root / "ATK_launcher.py"
    if not launcher.is_file() or not desktop.is_dir():
        raise ProjectError("Installation ou dossier Bureau introuvable.")
    interpreter = Path(python or getattr(sys, "_base_executable", sys.executable)).resolve()
    if sys.platform == "win32":
        candidate = interpreter.with_name("pythonw.exe")
        if candidate.is_file():
            interpreter = candidate
        path = desktop / "ATK.lnk"
        shell = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('"
                 + str(path).replace("'", "''") + "');$s.TargetPath='"
                 + str(interpreter).replace("'", "''") + "';$s.Arguments='"
                 + ('"' + str(launcher) + '"').replace("'", "''")
                 + "';$s.WorkingDirectory='"
                 + str(root).replace("'", "''") + "';$s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", shell],
                       check=True, capture_output=True, timeout=20)
    elif sys.platform == "darwin":
        path = desktop / "ATK.command"
        path.write_text("#!/bin/sh\ncd " + _quoted(str(root)) + "\nexec "
                        + _quoted(str(interpreter)) + " " + _quoted(str(launcher)) + "\n",
                        encoding="utf-8")
        path.chmod(0o755)
    else:
        path = desktop / "ATK.desktop"
        for value in (str(root), str(launcher), str(interpreter)):
            if any(c in value for c in "\r\n"):
                raise ProjectError("Chemin invalide pour un raccourci Bureau.")
        path.write_text("[Desktop Entry]\nType=Application\nName=ATK\n"
                        "Comment=ARLU Dev Tools Kits\nTerminal=false\n"
                        f"Exec={_quoted(str(interpreter))} {_quoted(str(launcher))}\n"
                        f"Path={root}\nCategories=Development;\n", encoding="utf-8")
        path.chmod(0o755)
    write_json(root / STATE, {"desktop_shortcut": str(path)})
    return path


def destination_for(root: Path, folder: Path) -> Path:
    root = Path(root).resolve()
    folder = Path(folder).expanduser().resolve()
    if folder == root or folder.is_relative_to(root):
        raise ProjectError("Choisissez un dossier hors de l’installation ATK.")
    if not folder.is_dir():
        raise ProjectError("Le dossier de destination est introuvable.")
    target = folder / root.name
    if target.exists() or target.is_symlink():
        raise ProjectError(f"Le dossier « {target.name} » existe déjà à destination.")
    if not (root / "ATK_launcher.py").is_file():
        raise ProjectError("Installation ATK introuvable.")
    return target


def relocate(root: Path, target: Path) -> None:
    """Exécuté dans un processus distinct après fermeture de l'interface."""
    root, target = Path(root), Path(target)
    destination_for(root, target.parent)
    shutil.move(str(root), str(target))
    locations = read_locations()
    if any(path.is_relative_to(root) for path in locations):
        _write_locations([
            target / path.relative_to(root) if path.is_relative_to(root) else path
            for path in locations
        ])
    state_file = target / STATE
    if state_file.is_file():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            shortcut = Path(state["desktop_shortcut"])
            if shortcut.exists():
                create_shortcut(target, shortcut.parent)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            pass  # The moved installation remains usable via its launcher.


def _wait_for_exit(pid: int) -> None:
    if sys.platform == "win32":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)
        if handle:
            ctypes.windll.kernel32.WaitForSingleObject(handle, 120_000)
            ctypes.windll.kernel32.CloseHandle(handle)
    else:
        for _ in range(1200):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)


def schedule_relocation(root: Path, folder: Path) -> Path:
    root = Path(root).resolve()
    target = destination_for(root, folder)
    home_override = os.environ.get("ATK_HOME")
    if home_override and Path(home_override).expanduser().resolve().is_relative_to(root):
        raise ProjectError("ATK_HOME pointe dans l’installation ; déplacez ce dossier séparément.")
    interpreter = Path(getattr(sys, "_base_executable", sys.executable)).resolve()
    if interpreter.is_relative_to(root):
        raise ProjectError("Python doit être installé hors du dossier ATK.")
    log = Path(folder) / ".atk-relocation.log"
    with log.open("a", encoding="utf-8") as output:
        subprocess.Popen([str(interpreter), "-m", "core.installation", "--relocate",
                          str(os.getpid()), str(root), str(target)], cwd=root,
                         stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                         start_new_session=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--relocate", nargs=3, metavar=("PID", "SOURCE", "DESTINATION"))
    arguments = parser.parse_args()
    if arguments.relocate:
        parent, source, destination = arguments.relocate
        _wait_for_exit(int(parent))
        relocate(Path(source), Path(destination))
