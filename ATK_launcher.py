"""Prépare l'environnement Python d'ATK et lance l'application."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path

from core import __version__, backup, environment
from core.project import (
    ProjectError,
    create_project,
    import_project,
    list_projects,
    open_project,
)
from core.security import SecurityError

LAUNCHER = Path(__file__).resolve()
VENV = LAUNCHER.parent / ".venv"
REQUIREMENTS = LAUNCHER.with_name("requirements.txt")
CHILD = "ATK_LAUNCHER_CHILD"


def terminal_color() -> bool:
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return False
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        kernel = ctypes.windll.kernel32
        handle = kernel.GetStdHandle(-11)
        mode = ctypes.c_uint()
        if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
            return bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
    except (AttributeError, OSError):
        pass
    return False


def status(label: str, message: str, color: str = "36") -> None:
    if not sys.stdout.isatty():
        return
    if terminal_color():
        label = f"\033[1;{color}m{label}\033[0m"
    print(f"{label} {message}", flush=True)


def startup_screen() -> None:
    if not sys.stdout.isatty():
        return
    if sys.platform != "win32" or terminal_color():
        print("\033[2J\033[H", end="", flush=True)
    else:
        os.system("cls")
    print(f"ATK — ARLU Dev Tools Kits {__version__}")
    print("─" * 42)
    status("[SYSTÈME]", platform.platform())
    status("[PYTHON]", platform.python_version())
    status("[DOSSIER]", str(LAUNCHER.parent))
    print()


def prepare_environment() -> Path:
    """Crée le venv au premier passage, puis installe les paquets depuis ce venv."""
    interpreter = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    in_venv = Path(sys.prefix).resolve() == VENV.resolve()

    location = VENV / ".atk-location"
    if VENV.is_dir() and (
        not location.is_file() or location.read_text(encoding="utf-8") != str(VENV.resolve())
    ):
        # Virtual environments contain absolute paths; recreate after moving ATK.
        shutil.rmtree(VENV)
    VENV.mkdir(exist_ok=True)
    with closing(sqlite3.connect(VENV / ".atk-install.lock", timeout=600)) as lock:
        # Sérialise la création et les installations si deux lanceurs démarrent ensemble.
        status("[ATTENTE]", "Vérification de l’environnement local…")
        lock.execute("BEGIN IMMEDIATE")
        if in_venv:
            if find_spec("pip") is None:
                status("[PIP]", "Installation de pip dans l’environnement…")
                subprocess.run([sys.executable, "-m", "ensurepip"], check=True)
            status("[PAQUETS]", f"Vérification et installation depuis {REQUIREMENTS.name}…")
            subprocess.run(
                [sys.executable, "-m", "pip", "--disable-pip-version-check", "install",
                 "--quiet", "--no-input", "-r", str(REQUIREMENTS)],
                check=True,
            )
            status("[PRÊT]", f"Dépendances installées dans {VENV}", "32")
        elif not (VENV / "pyvenv.cfg").is_file() or not interpreter.is_file():
            status("[ENVIRONNEMENT]", f"Création de {VENV}…")
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
            location.write_text(str(VENV.resolve()), encoding="utf-8")
        else:
            status("[ENVIRONNEMENT]", f"Environnement existant : {VENV}", "32")
    return interpreter


def ask(tool: str, arguments: dict) -> bool:
    if not sys.stdin.isatty():
        return False
    print(f"\n>>> L'agent demande « {tool} » {arguments}")
    return input(">>> Autoriser ? [o/N] ").strip().lower() in ("o", "oui")


def serve(args) -> None:
    from atk_mcp.server import AtkServer

    server = AtkServer(open_project(args.project), confirm=ask, notify=print,
                       level=args.level, port=args.port)
    server.start()
    print(server.prompt())
    print(f"Configuration client (jeton inclus) : {server.project.mcp / 'client_config.json'}")
    print("Ctrl+C pour arrêter.")
    try:
        while server.running:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog=LAUNCHER.name, description="ARLU Dev Tools Kits")
    root.add_argument("--version", action="version", version=__version__)
    sub = root.add_subparsers(dest="command")
    sub.add_parser("gui", help="interface graphique")
    sub.add_parser("list", help="lister les projets")
    sub.add_parser("create", help="créer un projet").add_argument("name")
    imported = sub.add_parser("import", help="importer un dossier")
    imported.add_argument("folder")
    imported.add_argument("--name")
    for name, text in (("backup", "sauvegarder"), ("backups", "lister les sauvegardes"),
                       ("venv", "créer le venv"), ("install", "installer requirements.txt")):
        sub.add_parser(name, help=text).add_argument("project")
    restore = sub.add_parser("restore", help="restaurer une sauvegarde")
    restore.add_argument("project")
    restore.add_argument("archive")
    server = sub.add_parser("serve", help="démarrer le serveur MCP")
    server.add_argument("project")
    server.add_argument("--port", type=int)
    server.add_argument("--level", choices=["read", "development", "advanced"])
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if os.environ.get(CHILD) != "1":
        startup_screen()
    if sys.version_info < (3, 12):
        print("ATK nécessite Python 3.12 ou plus récent.", file=sys.stderr)
        return 1
    try:
        interpreter = prepare_environment()
        if Path(sys.prefix).resolve() != VENV.resolve():
            arguments = sys.argv[1:] if argv is None else argv
            return subprocess.call([str(interpreter), str(LAUNCHER), *arguments],
                                   env={**os.environ, CHILD: "1"})
    except (OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        status("[ÉCHEC]", "Préparation de l’environnement interrompue.", "31")
        print(f"Impossible de préparer l’environnement .venv ({exc}).", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    status("[LANCEMENT]", args.command or "gui", "32")
    return run(args)


def run(args: argparse.Namespace) -> int:
    command = args.command or "gui"
    try:
        if command == "gui":
            try:
                from interface.dashboard import run as run_gui
            except ImportError as exc:
                print(f"Interface indisponible ({exc}).", file=sys.stderr)
                return 1
            return run_gui()
        if command == "list":
            print("\n".join(list_projects()))
        elif command == "create":
            print(create_project(args.name).root)
        elif command == "import":
            project, skipped = import_project(args.folder, args.name)
            print(project.root)
            if skipped:
                print("Ignorés :", ", ".join(skipped))
        elif command == "serve":
            serve(args)
        else:
            project = open_project(args.project)
            if command == "backup":
                print(json.dumps(backup.create_backup(project), indent=2, ensure_ascii=False))
            elif command == "backups":
                for item in backup.list_backups(project):
                    print(item["name"], item["size"])
            elif command == "venv":
                environment.create_venv(project, output=print)
            elif command == "install":
                from core import dependencies

                if not dependencies.install_dependencies(project, output=print)["ok"]:
                    return 1
            elif command == "restore":
                if input(f"Remplacer source/ par {args.archive} ? [o/N] ").lower() != "o":
                    return 1
                print(backup.restore_backup(project, args.archive))
    except (ProjectError, SecurityError, OSError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
