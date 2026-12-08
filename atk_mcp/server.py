"""Serveur MCP (HTTP Streamable) : authentification, permissions, journal."""

from __future__ import annotations

import functools
import hmac
import html
import inspect
import logging
import secrets
import subprocess
import threading
import time
from collections.abc import Callable
from logging.handlers import RotatingFileHandler

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from core import __version__
from core.project import Project, ProjectError, read_json, write_json
from core.security import SecurityError, redact
from testing.processes import ProcessManager

from . import permissions
from .prompt import build_prompt, client_config
from .tools import Tools, free_port, safe_message

HOST = "127.0.0.1"
Confirm = Callable[[str, dict], bool]
Notify = Callable[[str], None]


class BearerAuth:
    """Middleware ASGI : exige « Authorization: Bearer <jeton> »."""

    def __init__(self, app, token: str):
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            received = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(received, self.expected):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b"Unauthorized"})
                return
        elif scope["type"] != "lifespan":
            return
        await self.app(scope, receive, send)


class HelpSite:
    """Page locale publique ; le point MCP conserve son authentification."""

    def __init__(self, app, project_name: str):
        self.app = app
        self.project_name = html.escape(project_name)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] in ("/", "/index.html"):
            body = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ATK · Guide MCP</title><style>
body{{font:16px system-ui,sans-serif;background:#f2f5fa;color:#17233a;margin:0;padding:24px}}
main{{max-width:760px;margin:32px auto;background:white;padding:36px;border-radius:20px;
box-shadow:0 12px 40px #17233a16}}h1{{margin-top:0}}h2{{margin-top:32px}}
code,pre{{background:#edf1f8;border-radius:6px;padding:3px 6px}}pre{{padding:16px;overflow:auto}}
a{{color:#255bd4}}.note{{background:#e8efff;padding:14px;border-radius:10px}}
</style></head><body><main><h1>ATK · Serveur MCP</h1>
<p>Guide de connexion pour le projet <strong>{self.project_name}</strong>.</p>
<h2>1. Démarrer le serveur</h2><p>Dans ATK, ouvrez ce projet puis l’onglet
« Serveur MCP » et cliquez sur « Démarrer ».</p>
<h2>2. Copier la configuration</h2><p>Cliquez sur « Copier la configuration
(contient le jeton) », puis collez-la dans les paramètres MCP de votre client.
Le fichier <code>Mcp/client_config.json</code> contient aussi cette configuration.
Le point de connexion est <code>/mcp</code> sur l’adresse locale affichée dans ATK.</p>
<h2>3. Donner les consignes à l’agent</h2><p>Cliquez sur « Copier le prompt » et
ajoutez ce texte aux consignes de votre client. Le fichier <code>Mcp/prompt.txt</code>
contient la même version.</p><h2>4. Tester</h2><p>Demandez à votre agent de lister
les fichiers du projet. Les requêtes apparaissent dans l’onglet « Serveur MCP ».</p>
<p class="note">Gardez le jeton privé. Le serveur écoute uniquement sur votre ordinateur.
Les outils disponibles dépendent des permissions choisies dans « Paramètres » ;
redémarrez le serveur après un changement.</p></main></body></html>""".encode()
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"text/html; charset=utf-8"),
                                    (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def project_token(project: Project) -> str:
    """Jeton propre au projet, conservé hors de source/."""
    path = project.mcp / "token.json"
    token = read_json(path, {}).get("token")
    if not token:
        token = secrets.token_urlsafe(32)
        write_json(path, {"token": token}, private=True)
    return token


class AtkServer:
    def __init__(self, project: Project, *, confirm: Confirm | None = None,
                 notify: Notify | None = None, level: str | None = None,
                 port: int | None = None):
        settings = project.settings()
        self.project = project
        self.level = level or settings["permission"]
        if self.level not in permissions.LEVELS:
            raise ProjectError(f"Niveau d'autorisation inconnu : {self.level}")
        self.preferred_port = port if port is not None else settings["port"]
        self.confirm = confirm  # None : toute action sensible est refusée
        self.notify = notify
        self.manager = ProcessManager(project)
        self.token = project_token(project)
        self.port: int | None = None
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._confirm_lock = threading.Lock()
        self._logger = logging.getLogger(f"atk.{id(self)}")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}/mcp"

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _log(self, message: str) -> None:
        message = redact(message)
        self._logger.info(message)
        if self.notify:
            self.notify(message)

    def _wrap(self, name: str, method):
        @functools.wraps(method)
        def tool(*args, **kwargs):
            started = time.monotonic()
            self._log(f"{name} demandé")
            if not permissions.allowed(name, self.level):
                raise ToolError("Outil non autorisé à ce niveau.")
            if name in permissions.NEEDS_CONFIRMATION:
                with self._confirm_lock:
                    accepted = bool(self.confirm and self.confirm(name, kwargs))
                if not accepted:
                    self._log(f"{name} refusé par l'utilisateur")
                    raise ToolError("Action refusée : confirmation de l'utilisateur non obtenue.")
            try:
                return method(*args, **kwargs)
            except (ProjectError, SecurityError, OSError, subprocess.SubprocessError) as exc:
                self._log(f"{name} erreur : {exc}")
                raise ToolError(safe_message(exc)) from exc
            finally:
                self._log(f"{name} terminé en {time.monotonic() - started:.2f}s")

        tool.__signature__ = inspect.signature(method, eval_str=True)
        return tool

    def build(self) -> MCPServer:
        mcp = MCPServer("ATK", version=__version__, log_level="WARNING",
                        instructions=f"Outils de développement du projet {self.project.name}.")
        tools = self.tools = Tools(self.project, self.manager)
        for name in permissions.REQUIRED:
            if permissions.allowed(name, self.level):
                method = getattr(tools, name)
                mcp.add_tool(self._wrap(name, method), name=name, description=method.__doc__)
        return mcp

    def start(self) -> str:
        if self.running:
            return self.url
        self.project.mcp.mkdir(exist_ok=True)
        handler = RotatingFileHandler(self.project.mcp / "server.log", maxBytes=1_000_000,
                                      backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        self._logger.addHandler(handler)
        self.port = free_port(self.preferred_port)
        # host=127.0.0.1 active la protection anti « DNS rebinding » du SDK.
        app = HelpSite(BearerAuth(self.build().streamable_http_app(host=HOST), self.token),
                       self.project.name)
        self._server = uvicorn.Server(uvicorn.Config(
            app, host=HOST, port=self.port, log_level="warning", log_config=None,
            access_log=False, lifespan="on", timeout_graceful_shutdown=3))
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                self.stop()
                raise ProjectError(f"Le serveur MCP n'a pas démarré (port {self.port}).")
            time.sleep(0.02)
        write_json(self.project.mcp / "client_config.json",
                   client_config(self.url, self.token), private=True)
        (self.project.mcp / "prompt.txt").write_text(self.prompt(), encoding="utf-8")
        self._log(f"serveur démarré : {self.url} (niveau {self.level})")
        return self.url

    def prompt(self) -> str:
        return build_prompt(self.project.name, self.url, self.level)

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=8)
            self._log("serveur arrêté")
        self.manager.stop_all()
        if hasattr(self, "tools"):
            self.tools.web.call("close")
            self.tools.web.worker.shutdown(wait=True)
            del self.tools
        for handler in list(self._logger.handlers):
            handler.close()
            self._logger.removeHandler(handler)
        self._server = self._thread = None
