"""Les outils MCP. Chaque méthode publique de Tools est un outil."""

from __future__ import annotations

import fnmatch
import platform
import re
import socket
import sys

import psutil

from core import backup, dependencies, environment
from core.project import Project, ProjectError
from core.security import is_secret, iter_files, redact, safe_path
from testing import python_tests
from testing.web_tests import WebTests
from testing.processes import ProcessManager, parse_errors, parse_warnings

MAX_READ = 200_000
MAX_SEARCH_FILE = 1_000_000


class Tools:
    def __init__(self, project: Project, manager: ProcessManager):
        self.project = project
        self.manager = manager
        self.web = WebTests()

    # -- Analyse -----------------------------------------------------------
    def _files(self):
        return ((p, r) for p, r in iter_files(self.project.source) if not is_secret(r))

    def get_project_info(self) -> dict:
        """Informations générales sur le projet."""
        return {"name": self.project.name, "source": str(self.project.source),
                "has_requirements": (self.project.source / "requirements.txt").is_file(),
                "backups": len(backup.list_backups(self.project))}

    def get_file_tree(self, path: str = ".", max_entries: int = 1000) -> dict:
        """Arborescence des fichiers (hors caches, .git, .venv et fichiers sensibles)."""
        base = safe_path(self.project.source, path)
        if not base.is_dir():
            raise ProjectError(f"Dossier introuvable : {path}")
        limit = max(1, min(max_entries, 5000))
        files = []
        for _, relative in iter_files(base):
            if is_secret(relative):
                continue
            if len(files) >= limit:
                return {"files": files, "truncated": True}
            files.append(relative.as_posix())
        return {"files": files, "truncated": False}

    def read_file(self, path: str, start_line: int = 1, max_lines: int = 2000) -> dict:
        """Lit un fichier texte du projet."""
        file = safe_path(self.project.source, path)
        if not file.is_file():
            raise ProjectError(f"Fichier introuvable : {path}")
        if file.stat().st_size > 5_000_000:
            raise ProjectError("Fichier trop volumineux (plus de 5 Mo).")
        data = file.read_bytes()
        if b"\0" in data[:8000]:
            raise ProjectError("Fichier binaire.")
        lines = data.decode("utf-8", errors="replace").splitlines()
        start = max(start_line, 1) - 1
        chosen = lines[start:start + max(1, max_lines)]
        text = "\n".join(chosen)
        return {"content": redact(text[:MAX_READ]), "total_lines": len(lines),
                "truncated": len(text) > MAX_READ or start + len(chosen) < len(lines)}

    def search_files(self, pattern: str) -> list[str]:
        """Recherche des fichiers par nom (jokers * et ?)."""
        wanted = pattern.lower() if any(c in pattern for c in "*?[") else f"*{pattern.lower()}*"
        return [r.as_posix() for _, r in self._files()
                if fnmatch.fnmatch(r.name.lower(), wanted)
                or fnmatch.fnmatch(r.as_posix().lower(), wanted)][:500]

    def search_code(self, query: str, file_pattern: str = "*") -> list[dict]:
        """Recherche un texte (insensible à la casse) dans les fichiers."""
        if not query:
            raise ProjectError("Recherche vide.")
        needle, matches = query.lower(), []
        for path, relative in self._files():
            if not fnmatch.fnmatch(relative.name, file_pattern):
                continue
            if path.stat().st_size > MAX_SEARCH_FILE:
                continue
            data = path.read_bytes()
            if b"\0" in data[:8000]:
                continue
            for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                if needle in line.lower():
                    matches.append({"file": relative.as_posix(), "line": number,
                                    "text": redact(line.strip()[:300])})
                    if len(matches) >= 200:
                        return matches
        return matches

    def get_file_changes(self) -> dict:
        """Fichiers ajoutés, modifiés, supprimés depuis la dernière sauvegarde."""
        backups = backup.list_backups(self.project)
        if not backups:
            raise ProjectError("Aucune sauvegarde de référence.")
        return {"since": backups[0]["name"],
                **backup.compare_backups(self.project, backups[0]["name"])}

    def get_project_stats(self) -> dict:
        """Nombre de fichiers, taille et lignes par extension."""
        extensions: dict[str, dict] = {}
        total_files = total_size = 0
        for path, relative in self._files():
            size = path.stat().st_size
            entry = extensions.setdefault(relative.suffix.lower() or "(sans)",
                                          {"files": 0, "lines": 0})
            entry["files"] += 1
            if size <= MAX_SEARCH_FILE:
                data = path.read_bytes()
                if b"\0" not in data[:8000]:
                    entry["lines"] += data.count(b"\n")
            total_files += 1
            total_size += size
        return {"files": total_files, "size": total_size, "extensions": extensions}

    def get_environment(self) -> dict:
        """Système, Python et état du venv."""
        return {"os": platform.platform(), "atk_python": platform.python_version(),
                "venv": environment.venv_status(self.project)}

    # -- Exécution ---------------------------------------------------------
    def run_python(self, script: str = "", code: str = "", args: list[str] | None = None,
                   timeout: float = 60) -> dict:
        """Exécute un script (chemin relatif) ou du code Python, et attend la fin."""
        if bool(script) == bool(code):
            raise ProjectError("Indiquez soit « script », soit « code ».")
        command = (["-c", code, *(args or [])] if code
                   else self.manager.script_args(script, args))
        run = self.manager.start(command, script or "code en ligne",
                                 max(1, min(timeout, 600)))
        run.wait()
        return {**run.info(), "stdout": run.output("stdout"), "stderr": run.output("stderr")}

    def start_application(self, script: str, args: list[str] | None = None) -> dict:
        """Démarre un script en arrière-plan."""
        run = self.manager.start(self.manager.script_args(script, args), script)
        return run.info()

    def stop_application(self, run_id: int) -> dict:
        """Arrête un processus lancé par ATK (et ses enfants)."""
        run = self.manager.get(run_id)
        if run.running:
            run.stop()
        return run.info()

    def restart_application(self, run_id: int) -> dict:
        """Arrête puis relance la même commande."""
        run = self.manager.get(run_id)
        if run.running:
            run.stop()
        return self.manager.start(run.command[1:], run.label, python=run.command[0]).info()

    def get_processes(self) -> list[dict]:
        """Processus lancés par ATK durant cette session du serveur."""
        return [r.info() for r in list(self.manager.runs.values())]

    def get_exit_code(self, run_id: int | None = None) -> dict:
        """Code de sortie (null si le processus tourne encore)."""
        return self.manager.get(run_id).info()

    def get_output(self, run_id: int | None = None, stream: str = "", tail: int = 200) -> str:
        """Sorties d'une exécution ; stream = stdout, stderr ou vide."""
        if stream not in ("", "stdout", "stderr"):
            raise ProjectError("stream doit valoir stdout, stderr ou être vide.")
        return self.manager.get(run_id).output(stream or None, tail)

    # -- Erreurs et journaux ----------------------------------------------
    def get_errors(self, run_id: int | None = None) -> list[dict]:
        """Erreurs Python d'une exécution (la dernière par défaut)."""
        return parse_errors(self.manager.get(run_id))

    def get_warnings(self, run_id: int | None = None) -> list[str]:
        """Avertissements d'une exécution."""
        return parse_warnings(self.manager.get(run_id))

    def get_traceback(self, run_id: int | None = None) -> str:
        """Dernière trace complète."""
        errors = parse_errors(self.manager.get(run_id))
        return errors[-1]["traceback"] if errors else ""

    def get_console(self, tail: int = 200) -> str:
        """Sorties de la dernière exécution."""
        return self.manager.get().output(tail=tail)

    def get_logs(self, tail: int = 100) -> list[str]:
        """Dernières lignes du journal du serveur MCP."""
        path = self.project.mcp / "server.log"
        if not path.is_file():
            return []
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[
            -max(1, min(tail, 1000)):]

    def get_error_history(self) -> list[dict]:
        """Erreurs de toutes les exécutions de la session."""
        return [e for r in list(self.manager.runs.values()) for e in parse_errors(r)][-100:]

    def open_page(self, url: str) -> dict:
        """Test web local : open_page."""
        return self.web.call("open_page", url)

    def take_screenshot(self) -> dict:
        """Test web local : take_screenshot."""
        return self.web.call("take_screenshot")

    def click_element(self, selector: str) -> dict:
        """Test web local : click_element."""
        return self.web.call("click_element", selector)

    def fill_input(self, selector: str, text: str) -> dict:
        """Test web local : fill_input."""
        return self.web.call("fill_input", selector, text)

    def scroll_page(self, pixels: int) -> dict:
        """Test web local : scroll_page."""
        return self.web.call("scroll_page", pixels)

    def get_dom(self) -> dict:
        """Test web local : get_dom."""
        return self.web.call("get_dom")

    def get_browser_errors(self) -> list:
        """Test web local : get_browser_errors."""
        return self.web.call("get_browser_errors")

    def get_network_errors(self) -> list:
        """Test web local : get_network_errors."""
        return self.web.call("get_network_errors")

    def test_responsive(self, width: int, height: int) -> dict:
        """Test web local : test_responsive."""
        return self.web.call("test_responsive", width, height)

    def get_performance(self) -> list:
        """Test web local : get_performance."""
        return self.web.call("get_performance")

    def reload_page(self) -> dict:
        """Test web local : reload_page."""
        return self.web.call("reload_page")

    # -- Environnement -----------------------------------------------------
    def get_python_version(self) -> dict:
        """Version du venv et installations Python détectées."""
        return {"venv": environment.venv_status(self.project)["python_version"],
                "installed": environment.detect_pythons()}

    def get_venv_status(self) -> dict:
        """État de source/.venv."""
        return environment.venv_status(self.project)

    def create_venv(self, recreate: bool = False) -> dict:
        """Crée (ou recrée) source/.venv. Confirmation utilisateur requise."""
        return environment.create_venv(self.project, recreate=recreate)

    def list_dependencies(self) -> list[dict]:
        """Paquets installés dans le venv."""
        return dependencies.list_dependencies(self.project)

    def install_dependencies(self, upgrade: bool = False) -> dict:
        """Installe requirements.txt dans le venv. Confirmation utilisateur requise."""
        return dependencies.install_dependencies(self.project, upgrade=upgrade)

    def check_dependencies(self) -> dict:
        """Dépendances manquantes ou de version incorrecte."""
        return dependencies.check_dependencies(self.project)

    def check_conflicts(self) -> dict:
        """pip check dans le venv."""
        return dependencies.check_conflicts(self.project)

    def generate_requirements(self) -> dict:
        """Génère requirements.txt (pip freeze), en conservant l'ancien."""
        return dependencies.generate_requirements(self.project)

    # -- Tests et qualité --------------------------------------------------
    def run_tests(self, path: str = ".", timeout: float = 300) -> dict:
        """Exécute pytest."""
        return python_tests.run_tests(self.project, self.manager, path,
                                      max(1, min(timeout, 900)))

    def get_test_results(self) -> dict:
        """Résultats des derniers tests."""
        return python_tests.last_test_results(self.project)

    def check_syntax(self, path: str = ".") -> dict:
        """Vérifie la syntaxe Python sans exécuter."""
        return python_tests.check_syntax(self.project, path)

    def lint_code(self, path: str = ".") -> dict:
        """Analyse qualité avec Ruff, sans modification."""
        return python_tests.lint_code(self.project, path)

    def get_coverage(self, path: str = ".", timeout: float = 300) -> dict:
        """Exécute pytest avec pytest-cov installé dans le venv du projet."""
        target = safe_path(self.project.source, path)
        run = self.manager.start(["-m", "pytest", "--cov=.", "--cov-report=term", str(target)], "coverage", max(1,min(timeout,900)))
        run.wait()
        return {**run.info(), "output": run.output(tail=300)}

    def benchmark(self, script: str, repetitions: int = 3, timeout: float = 30) -> dict:
        """Mesure plusieurs exécutions d'un script autorisé."""
        import statistics
        durations = []
        for _ in range(max(1,min(repetitions,5))):
            run = self.manager.start(self.manager.script_args(script, []), script, max(1,min(timeout,60)))
            run.wait()
            if run.process.returncode != 0:
                return {"ok": False, "output": run.output(tail=100)}
            durations.append(run.duration())
        return {"ok": True, "seconds": durations, "median": statistics.median(durations)}

    def get_gpu_usage(self) -> dict:
        """Statistiques NVIDIA si NVML est disponible."""
        try:
            import pynvml as nv
            nv.nvmlInit()
        except Exception:
            return {"available": False, "reason": "NVML indisponible"}
        try:
            return {"available": True, "devices": [{"index": i, "percent": nv.nvmlDeviceGetUtilizationRates(nv.nvmlDeviceGetHandleByIndex(i)).gpu} for i in range(nv.nvmlDeviceGetCount())]}
        finally:
            nv.nvmlShutdown()

    # -- Sauvegardes -------------------------------------------------------
    def create_backup(self, full: bool = False) -> dict:
        """Crée une sauvegarde ZIP de source/."""
        return backup.create_backup(self.project, full=full)

    def list_backups(self) -> list[dict]:
        """Liste des sauvegardes, la plus récente d'abord."""
        return backup.list_backups(self.project)

    def compare_backups(self, old: str, new: str = "") -> dict:
        """Compare deux sauvegardes, ou une sauvegarde à l'état actuel."""
        return backup.compare_backups(self.project, old, new or None)

    def get_backup_info(self, name: str) -> dict:
        """Détails et vérification d'intégrité d'une sauvegarde."""
        return backup.backup_info(self.project, name)

    def restore_backup(self, name: str) -> dict:
        """Restaure une sauvegarde. Confirmation utilisateur requise."""
        backup.backup_path(self.project, name)
        self.manager.stop_all()
        return backup.restore_backup(self.project, name)

    # -- Système -----------------------------------------------------------
    def get_cpu_usage(self) -> dict:
        """Utilisation CPU."""
        return {"percent": psutil.cpu_percent(interval=0.2), "cores": psutil.cpu_count()}

    def get_ram_usage(self) -> dict:
        """Utilisation de la mémoire."""
        memory = psutil.virtual_memory()
        return {"total": memory.total, "available": memory.available, "percent": memory.percent}

    def get_disk_usage(self) -> dict:
        """Espace disque du volume du projet."""
        usage = psutil.disk_usage(str(self.project.root))
        return {"total": usage.total, "free": usage.free, "percent": usage.percent}

    def get_used_ports(self) -> list[int]:
        """Ports TCP en écoute visibles par ATK."""
        try:
            connections = psutil.net_connections("tcp")
        except psutil.AccessDenied as exc:
            raise ProjectError(f"Accès refusé par le système ({sys.platform}).") from exc
        return sorted({c.laddr.port for c in connections if c.status == psutil.CONN_LISTEN})

    def get_execution_time(self, run_id: int | None = None) -> dict:
        """Durée d'une exécution."""
        run = self.manager.get(run_id)
        return {"run_id": run.id, "duration_s": run.duration(), "running": run.running}


def free_port(preferred: int) -> int:
    """Port préféré s'il est libre, sinon un port attribué par le système."""
    for port in (preferred, 0):
        with socket.socket() as sock:
            if sys.platform != "win32":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except (OSError, OverflowError):
                continue
            return sock.getsockname()[1]
    raise ProjectError("Aucun port disponible.")


def safe_message(exc: Exception) -> str:
    """Message d'erreur renvoyé au client, masqué."""
    return redact(re.sub(r"\s+", " ", str(exc))[:2000])
