"""Tests et qualité : pytest, syntaxe, ruff."""

from __future__ import annotations

import ast
import importlib.util
import shutil
import subprocess
import sys
import tokenize
import xml.etree.ElementTree as ET
from datetime import datetime

from core.environment import project_python
from core.project import Project, ProjectError, read_json, write_json
from core.security import iter_files, redact, safe_path

from .processes import ProcessManager, clean_env


def check_syntax(project: Project, path: str = ".") -> dict:
    """Analyse la syntaxe sans exécuter le code (grammaire du Python d'ATK)."""
    target = safe_path(project.source, path)
    root = project.source.resolve()
    if target.is_file():
        files = [target]
    else:
        files = [p for p, _ in iter_files(target) if p.suffix == ".py"]
    errors = []
    for file in files:
        relative = file.relative_to(root).as_posix()
        try:
            with tokenize.open(file) as handle:
                ast.parse(handle.read(), relative)
        except SyntaxError as exc:
            errors.append({"file": relative, "line": exc.lineno, "message": exc.msg})
        except (ValueError, UnicodeError) as exc:
            errors.append({"file": relative, "line": None, "message": str(exc)})
    return {"checked": len(files), "ok": not errors, "errors": errors}


def lint_code(project: Project, path: str = ".") -> dict:
    target = safe_path(project.source, path)
    if shutil.which("ruff"):
        command = [shutil.which("ruff")]
    elif not getattr(sys, "frozen", False) and importlib.util.find_spec("ruff"):
        command = [sys.executable, "-m", "ruff"]
    else:
        raise ProjectError("Ruff n'est pas installé (pip install ruff).")
    result = subprocess.run(
        [*command, "check", "--no-cache", "--no-fix", "--output-format=concise", "--",
         str(target)], cwd=project.source, capture_output=True, text=True, timeout=120)
    return {"ok": result.returncode == 0,
            "output": redact((result.stdout + result.stderr)[-20000:])}


def run_tests(project: Project, manager: ProcessManager, path: str = ".",
              timeout: float = 300) -> dict:
    """Lance pytest avec le Python du projet et enregistre un rapport."""
    target = safe_path(project.source, path)
    python = project_python(project)
    probe = subprocess.run([python, "-c", "import pytest"], env=clean_env(),
                           capture_output=True, timeout=60)
    if probe.returncode:
        raise ProjectError("pytest n'est pas installé dans l'environnement du projet.")
    reports = project.core / "reports"
    reports.mkdir(exist_ok=True)
    xml = reports / "junit.xml"
    xml.unlink(missing_ok=True)
    run = manager.start(["-m", "pytest", "-q", "-p", "no:cacheprovider",
                         f"--junitxml={xml}", str(target)], f"pytest {path}", timeout, python)
    run.wait()
    result = {"date": datetime.now().isoformat(timespec="seconds"), "run_id": run.id,
              "exit_code": run.process.returncode, "timed_out": run.timed_out,
              "ok": run.process.returncode == 0, "output": run.output(tail=300),
              "total": 0, "failures": 0, "errors": 0, "skipped": 0, "failed_tests": []}
    if xml.is_file():
        tree = ET.parse(xml).getroot()
        for suite in tree.iter("testsuite"):
            for key, attribute in (("total", "tests"), ("failures", "failures"),
                                   ("errors", "errors"), ("skipped", "skipped")):
                result[key] += int(suite.get(attribute, 0))
        for case in tree.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                result["failed_tests"].append(f"{case.get('classname')}::{case.get('name')}")
        xml.unlink()  # le XML brut peut contenir des sorties non masquées
    write_json(reports / "last_tests.json", result)
    return result


def last_test_results(project: Project) -> dict:
    result = read_json(project.core / "reports" / "last_tests.json", None)
    if result is None:
        raise ProjectError("Aucun test exécuté pour le moment.")
    return result
