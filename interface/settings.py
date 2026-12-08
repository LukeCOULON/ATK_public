"""Onglet Paramètres."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QFormLayout,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from atk_mcp.permissions import LABELS

from .design import Button as QPushButton
from .design import ComboBox as QComboBox
from .design import SpinBox as QSpinBox
from .design import card, heading


class SettingsTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        heading(
            layout,
            "Paramètres du projet",
            "Ajustez les accès de votre agent et les règles de sauvegarde.",
        )
        panel, content = card()
        form = QFormLayout()
        form.setSpacing(16)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        content.addLayout(form)
        panel.setMaximumWidth(700)
        layout.addWidget(panel)
        layout.addStretch()
        self.permission = QComboBox()
        for key, label in LABELS.items():
            self.permission.addItem(label, key)
        self.permission.setMaximumWidth(340)
        self.port = QSpinBox()
        self.port.setMaximumWidth(130)
        self.port.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
        self.port.setRange(1024, 65535)
        self.exclusions = QPlainTextEdit()
        self.exclusions.setFixedHeight(150)
        self.auto_backup = QCheckBox("Activer les sauvegardes automatiques")
        self.auto_backup_minutes = QSpinBox()
        self.auto_backup_minutes.setRange(1, 10080)
        self.auto_backup_minutes.setSuffix(" min")
        self.auto_backup_minutes.setMaximumWidth(150)
        save = QPushButton("Enregistrer les paramètres", primary=True)
        save.clicked.connect(self.save)
        form.addRow("Permissions MCP", self.permission)
        form.addRow("Port préféré", self.port)
        form.addRow("Exclusions (une par ligne)", self.exclusions)
        form.addRow("Sauvegardes automatiques", self.auto_backup)
        form.addRow("Intervalle", self.auto_backup_minutes)
        content.addWidget(save, 0, Qt.AlignmentFlag.AlignLeft)

    def refresh(self) -> None:
        settings = self.window.project.settings()
        self.permission.setCurrentIndex(self.permission.findData(settings["permission"]))
        self.port.setValue(settings["port"])
        self.exclusions.setPlainText("\n".join(settings["exclusions"]))
        self.auto_backup.setChecked(bool(settings["auto_backup"]))
        self.auto_backup_minutes.setValue(int(settings["auto_backup_minutes"]))

    def save(self) -> None:
        self.window.project.save_settings(
            permission=self.permission.currentData(),
            port=self.port.value(),
            exclusions=[x.strip() for x in self.exclusions.toPlainText().splitlines() if x.strip()],
            auto_backup=self.auto_backup.isChecked(),
            auto_backup_minutes=self.auto_backup_minutes.value(),
        )
        self.window.schedule_auto_backup()
        self.window.log("Paramètres enregistrés (redémarrez le serveur MCP pour les appliquer).")
