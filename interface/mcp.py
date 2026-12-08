"""Onglet Serveur MCP."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from atk_mcp.permissions import LABELS
from atk_mcp.prompt import client_config
from atk_mcp.server import AtkServer

from .design import Button as QPushButton
from .design import heading, label


class McpTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.server: AtkServer | None = None
        layout = QVBoxLayout(self)
        heading(
            layout,
            "Serveur MCP",
            "Connectez votre agent à ce projet avec les permissions de votre choix.",
        )
        self.status = label("", "status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QVBoxLayout()
        self.toggle = QPushButton(primary=True)
        self.toggle.clicked.connect(self.switch)
        self.copy_prompt = QPushButton("Copier le prompt")
        self.copy_prompt.clicked.connect(
            lambda: QApplication.clipboard().setText(self.server.prompt())
        )
        self.copy_config = QPushButton("Copier la configuration (contient le jeton)")
        self.guide = QPushButton("Ouvrir le guide MCP")
        self.guide.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(f"http://127.0.0.1:{self.server.port}/")
        ) if self.server and self.server.running else None)
        self.copy_config.clicked.connect(
            lambda: QApplication.clipboard().setText(
                json.dumps(client_config(self.server.url, self.server.token), indent=2)
            )
        )
        for widget in (self.toggle, self.copy_prompt, self.copy_config, self.guide):
            row.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft)
        row.setSpacing(12)
        layout.addLayout(row)
        layout.addWidget(label("HISTORIQUE DES REQUÊTES", "eyebrow"))
        self.requests = QPlainTextEdit(readOnly=True)
        self.requests.setMaximumBlockCount(2000)
        self.requests.setPlaceholderText(
            "Les requêtes de votre agent apparaîtront ici après le démarrage du serveur."
        )
        layout.addWidget(self.requests, 1)
        window.bus.request.connect(self.requests.appendPlainText)
        self.refresh()

    def refresh(self) -> None:
        running = bool(self.server and self.server.running)
        self.toggle.setText("Arrêter" if running else "Démarrer")
        self.copy_prompt.setEnabled(running)
        self.copy_config.setEnabled(running)
        self.guide.setEnabled(running)
        self.status.setText(
            f"Actif : {self.server.url} — niveau {LABELS[self.server.level]}"
            if running
            else "Serveur arrêté"
        )

    def switch(self) -> None:
        if self.server and self.server.running:
            self.stop()
            return
        if self.window.tasks.busy:
            self.window.log("Attendez la fin de l'opération en cours.")
            return
        try:
            self.server = AtkServer(
                self.window.project,
                confirm=self.window.tasks.ask_from_thread,
                notify=self.window.bus.request.emit,
            )
            self.server.start()
        except Exception as exc:  # noqa: BLE001 - displayed at the GUI boundary
            self.server = None
            self.window.log(f"✖ {exc}")
        self.refresh()

    def stop(self) -> None:
        if self.server:
            self.server.stop()
            self.server = None
        self.refresh()
