"""Dépendances : liste, vérification, installation, génération de requirements.txt."""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime
from importlib import metadata

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from .environment import Output, run_streamed, venv_dir, venv_python, venv_status
from .project import Project, ProjectError
from .security import is_link, redact, safe_path


def _require_venv(project: Project) -> str:
    if is_link(venv_dir(project)) or not venv_status(project)["valid"]:
        raise ProjectError("Aucun venv valide dans source/.venv.")
    return str(venv_python(project))


def list_dependencies(project: Project) -> list[dict]:
    """Lit les métadonnées installées, sans lancer l'interpréteur du venv."""
    root = venv_dir(project)
    paths = [str(p) for pattern in ("lib/python*/site-packages", "Lib/site-packages")
             for p in root.glob(pattern) if p.resolve().is_relative_to(project.source.resolve())]
    found = {}
    for dist in metadata.distributions(path=paths) if paths else []:
        name = dist.metadata["Name"]
        if name:
            found[canonicalize_name(name)] = {"name": name, "version": dist.version}
    return [found[key] for key in sorted(found)]


def check_dependencies(project: Project) -> dict:
    """Compare requirements.txt aux paquets installés."""
    path = safe_path(project.source, "requirements.txt")
    if not path.is_file():
        return {"requirements": False, "missing": [], "mismatched": [], "unchecked": [],
                "synchronized": None}
    installed = {canonicalize_name(d["name"]): d["version"] for d in list_dependencies(project)}
    missing, mismatched, unchecked = [], [], []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        text = line.split(" #")[0].strip()
        if not text or text.startswith("#"):
            continue
        try:
            requirement = Requirement(text)
        except InvalidRequirement:
            unchecked.append(redact(text))  # options pip, URL, -r, -e…
            continue
        if requirement.marker and not requirement.marker.evaluate():
            continue
        version = installed.get(canonicalize_name(requirement.name))
        if version is None:
            missing.append(text)
        elif not requirement.specifier.contains(version, prereleases=True):
            mismatched.append({"requirement": text, "installed": version})
    return {"requirements": True, "missing": missing, "mismatched": mismatched,
            "unchecked": unchecked, "synchronized": not (missing or mismatched)}


def check_conflicts(project: Project) -> dict:
    code, text = run_streamed([_require_venv(project), "-m", "pip", "check"], project.source,
                              timeout=120)
    return {"ok": code == 0, "output": text}


def install_dependencies(project: Project, *, upgrade: bool = False,
                         output: Output | None = None) -> dict:
    python = _require_venv(project)
    if not safe_path(project.source, "requirements.txt").is_file():
        raise ProjectError("source/requirements.txt est absent.")
    command = [python, "-m", "pip", "install", "--no-input", "-r", "requirements.txt"]
    if upgrade:
        command.append("--upgrade")
    code, text = run_streamed(command, project.source, output)
    project.log("install_dependencies", f"code {code}")
    return {"ok": code == 0, "exit_code": code, "output": text[-20000:]}


def generate_requirements(project: Project) -> dict:
    """pip freeze vers requirements.txt ; l'ancien fichier est conservé dans reports/."""
    result = subprocess.run([_require_venv(project), "-m", "pip", "freeze"],
                            cwd=project.source, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise ProjectError(f"pip freeze a échoué : {result.stderr[-2000:]}")
    path = safe_path(project.source, "requirements.txt")
    previous = None
    if path.is_file():
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
        previous = project.core / "reports" / f"requirements.{stamp}.txt"
        previous.parent.mkdir(exist_ok=True)
        shutil.copy2(path, previous)
    path.write_text(result.stdout, encoding="utf-8")
    project.log("generate_requirements")
    return {"packages": len(result.stdout.splitlines()),
            "previous": str(previous) if previous else None}
