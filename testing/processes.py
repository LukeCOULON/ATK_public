"""Processus du projet : lancement, sorties bornées, arrêt de l'arbre, analyse d'erreurs."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from collections import deque
from datetime import datetime

import psutil

from core.environment import project_python
from core.project import Project, ProjectError
from core.security import redact, safe_path

MAX_RUNNING = 5
MAX_LINES = 5000
MAX_LINE = 4000
_SENSITIVE_ENV = re.compile(r"(?i)(token|secret|passw|api_?key|private_?key|credential|auth)")


def clean_env() -> dict:
    """Environnement transmis aux programmes, sans variables d'apparence secrète."""
    env = {k: v for k, v in os.environ.items() if not _SENSITIVE_ENV.search(k)}
    for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
        env.pop(key, None)
    env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return env


def kill_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
        victims = [*parent.children(recursive=True), parent]
    except psutil.NoSuchProcess:
        return
    for process in victims:
        try:
            process.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(victims, timeout=3)
    for process in alive:
        try:
            process.kill()
        except psutil.NoSuchProcess:
            pass


class Run:
    def __init__(self, run_id: int, command: list[str], label: str, cwd: str,
                 timeout: float | None):
        self.id, self.label, self.command = run_id, label, command
        self.started = datetime.now().isoformat(timespec="seconds")
        self._start = time.monotonic()
        self._end: float | None = None
        self.timed_out = False
        self.lines: deque[tuple[str, str]] = deque(maxlen=MAX_LINES)
        self.process = subprocess.Popen(
            command, cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
            errors="replace", start_new_session=os.name == "posix")
        self._readers = [threading.Thread(target=self._read, args=args, daemon=True) for args in
                         ((self.process.stdout, "stdout"), (self.process.stderr, "stderr"))]
        for thread in self._readers:
            thread.start()
        self._timer = None
        if timeout:
            self._timer = threading.Timer(timeout, self._expire)
            self._timer.daemon = True
            self._timer.start()

    def _read(self, stream, name: str) -> None:
        with stream:
            while line := stream.readline(MAX_LINE):
                self.lines.append((name, redact(line.rstrip("\n"))))

    def _expire(self) -> None:
        if self.process.poll() is None:
            self.timed_out = True
            self.stop()

    def stop(self) -> None:
        if os.name == "posix":
            # Inclut les enfants orphelins restés dans le groupe.
            import signal
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        kill_tree(self.process.pid)
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()

    def wait(self) -> None:
        self.process.wait()
        for thread in self._readers:
            thread.join(timeout=2)
        if self._timer:
            self._timer.cancel()

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    def duration(self) -> float:
        if not self.running and self._end is None:
            self._end = time.monotonic()
        return round((self._end or time.monotonic()) - self._start, 3)

    def info(self) -> dict:
        return {"run_id": self.id, "label": self.label, "pid": self.process.pid,
                "started": self.started, "running": self.running,
                "exit_code": self.process.poll(), "timed_out": self.timed_out,
                "duration_s": self.duration()}

    def output(self, stream: str | None = None, tail: int = 200) -> str:
        lines = [text for name, text in list(self.lines) if stream in (None, name)]
        return "\n".join(lines[-max(1, min(tail, MAX_LINES)):])


class ProcessManager:
    def __init__(self, project: Project):
        self.project = project
        self.runs: dict[int, Run] = {}
        self._lock = threading.Lock()
        self._next = 1

    def start(self, args: list[str], label: str, timeout: float | None = None,
              python: str | None = None) -> Run:
        with self._lock:
            if sum(r.running for r in self.runs.values()) >= MAX_RUNNING:
                raise ProjectError(f"Limite de {MAX_RUNNING} processus simultanés atteinte.")
            command = [python or project_python(self.project), *args]
            run = Run(self._next, command, label, str(self.project.source), timeout)
            self.runs[run.id] = run
            self._next += 1
            for old in [r for r in self.runs.values() if not r.running][:-50]:
                del self.runs[old.id]
        self.project.log("run", redact(label))
        return run

    def script_args(self, script: str, args: list[str] | None) -> list[str]:
        path = safe_path(self.project.source, script)
        if not path.is_file() or path.suffix not in (".py", ".pyw"):
            raise ProjectError(f"Script Python introuvable : {script}")
        return [str(path), *(args or [])]

    def get(self, run_id: int | None = None) -> Run:
        """Exécution demandée, ou la plus récente."""
        if not self.runs:
            raise ProjectError("Aucune exécution pour le moment.")
        if run_id is None:
            return self.runs[max(self.runs)]
        if run_id not in self.runs:
            raise ProjectError(f"Exécution inconnue : {run_id}")
        return self.runs[run_id]

    def stop_all(self) -> None:
        for run in list(self.runs.values()):
            if run.running:
                run.stop()


_FRAME = re.compile(r'^\s*File "(?P<file>[^"]+)", line (?P<line>\d+)')
_EXCEPTION = re.compile(
    r"^(?P<type>[\w.]*(?:Error|Exception|Exit|Interrupt|Warning|Group))(?::\s*(?P<message>.*))?$")


def parse_errors(run: Run) -> list[dict]:
    """Extrait les traces Python de stderr."""
    errors, trace = [], []
    frame: dict = {}
    for line in [text for name, text in list(run.lines) if name == "stderr"]:
        if line.startswith("Traceback (most recent call last)") or (
                not trace and _FRAME.match(line)):  # SyntaxError : pas d'en-tête
            trace, frame = [line], {}
            if match := _FRAME.match(line):
                frame = match.groupdict()
            continue
        if not trace:
            continue
        trace.append(line)
        if match := _FRAME.match(line):
            frame = match.groupdict()
        elif not line.startswith((" ", "\t")) and (match := _EXCEPTION.match(line)):
            errors.append({
                "run_id": run.id, "type": match["type"], "message": match["message"] or "",
                "date": run.started, "file": frame.get("file"),
                "line": int(frame["line"]) if frame else None, "traceback": "\n".join(trace)})
            trace = []
    return errors


def parse_warnings(run: Run) -> list[str]:
    return [text for _, text in list(run.lines)
            if re.search(r"\b\w*Warning\b|\bWARNING\b", text)]
