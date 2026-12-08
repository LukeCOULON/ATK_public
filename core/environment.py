"""Détection de Python et gestion de source/.venv."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from .project import Project, ProjectError, remove_tree
from .security import is_link, redact

Output = Callable[[str], None]


def venv_dir(project: Project) -> Path:
    return project.source / ".venv"


def venv_python(project: Project) -> Path:
    sub = ("Scripts", "python.exe") if sys.platform == "win32" else ("bin", "python")
    return venv_dir(project).joinpath(*sub)


def detect_pythons() -> list[dict]:
    names = ["python3", "python", *(f"python3.{i}" for i in range(9, 16))]
    candidates = [p for n in names if (p := shutil.which(n))]
    if sys.platform == "win32" and shutil.which("py"):
        listing = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=15)
        candidates += [line.split(None, 1)[-1].lstrip("* ").strip()
                       for line in listing.stdout.splitlines() if line.strip().endswith(".exe")]
    found, seen = [], set()
    for path in candidates:
        try:
            result = subprocess.run(
                [path, "-I", "-c", "import sys,platform;print(sys.executable);"
                 "print(platform.python_version())"],
                capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            continue
        lines = result.stdout.split("\n")
        if result.returncode == 0 and len(lines) >= 2 and lines[0] not in seen:
            seen.add(lines[0])
            found.append({"path": lines[0], "version": lines[1]})
    return found


def default_python() -> str:
    if not getattr(sys, "frozen", False):
        return getattr(sys, "_base_executable", None) or sys.executable
    pythons = detect_pythons()  # application PyInstaller : sys.executable est ATK
    if not pythons:
        raise ProjectError("Aucune installation Python détectée.")
    return pythons[0]["path"]


def project_python(project: Project) -> str:
    python = venv_python(project)
    return str(python) if python.is_file() else default_python()


def venv_status(project: Project) -> dict:
    """État du venv, sans exécuter de code du projet."""
    config = venv_dir(project) / "pyvenv.cfg"
    exists = venv_dir(project).is_dir()
    valid = config.is_file() and venv_python(project).is_file()
    version = None
    if config.is_file():
        for line in config.read_text(encoding="utf-8", errors="ignore").splitlines():
            key, _, value = line.partition("=")
            if key.strip() in ("version", "version_info"):
                version = value.strip()
    return {"exists": exists, "valid": valid, "python_version": version,
            "path": str(venv_dir(project))}


def run_streamed(command: list[str], cwd: Path, output: Output | None = None,
                 timeout: float = 900) -> tuple[int, str]:
    """Exécute une commande en relayant ses sorties ligne par ligne."""
    process = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                               errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    timer = threading.Timer(timeout, process.kill)
    timer.start()
    lines: list[str] = []
    try:
        for line in process.stdout:
            line = redact(line.rstrip("\n"))
            lines.append(line)
            del lines[:-2000]
            if output:
                output(line)
        code = process.wait()
    finally:
        timer.cancel()
        process.stdout.close()
    return code, "\n".join(lines)


def create_venv(project: Project, python: str | None = None, *, recreate: bool = False,
                output: Output | None = None) -> dict:
    target = venv_dir(project)
    if is_link(target):
        raise ProjectError("source/.venv est un lien : opération refusée.")
    if target.exists():
        if not recreate:
            raise ProjectError("Le venv existe déjà (utilisez « Recréer »).")
        if not remove_tree(target):
            raise ProjectError("Suppression du venv impossible (fichiers utilisés ?).")
    code, text = run_streamed([python or default_python(), "-m", "venv", str(target)],
                              project.source, output)
    if code:
        raise ProjectError(f"Création du venv impossible :\n{text}")
    project.log("create_venv", python or "")
    return venv_status(project)
