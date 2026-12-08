"""Onglet Sauvegardes."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QVBoxLayout,
    QWidget,
)

from core import backup

from .common import confirm
from .design import Button as QPushButton
from .design import CheckBox as QCheckBox
from .design import heading, label


class BackupTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        heading(
            layout,
            "Sauvegardes",
            "Conservez un point de retour. Comparez, vérifiez et restaurez vos versions.",
        )
        top = QHBoxLayout()
        save = QPushButton("Créer une sauvegarde", primary=True)
        save.clicked.connect(self.save)
        self.full = QCheckBox("Sauvegarde complète (sans exclusions)")
        cancel = self.cancel_button = QPushButton("Annuler l'opération")
        cancel.setEnabled(window.tasks.busy)
        window.bus.progress.connect(self.progress_changed)
        cancel.clicked.connect(window.tasks.cancel.set)
        top.addWidget(save)

        top.addStretch()
        top.addWidget(cancel)
        layout.addLayout(top)
        layout.addWidget(self.full)
        self.items = QListWidget()
        layout.addWidget(self.items)
        self.empty = label(
            "Aucune sauvegarde. Créez un premier point de retour pour ce projet.", "muted"
        )
        layout.addWidget(self.empty)
        bottom = QHBoxLayout()
        self.actions = []
        for text, slot in (
            ("Vérifier", self.verify),
            ("Comparer à l'actuel", self.compare),
            ("Restaurer…", self.restore),
            ("Supprimer…", self.delete),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            bottom.addWidget(button)
            button.setEnabled(False)
            self.actions.append(button)
        bottom.addStretch()
        layout.addLayout(bottom)
        self.items.itemSelectionChanged.connect(self.update_selection)

    def progress_changed(self, value):
        self.cancel_button.setEnabled(value < 100)

    def update_selection(self):
        for button in self.actions:
            button.setEnabled(self.items.currentItem() is not None)

    def refresh(self) -> None:
        self.items.clear()
        for item in backup.list_backups(self.window.project):
            self.items.addItem(f"{item['name']}  —  {item['size'] / 1024:.1f} Ko")

        self.empty.setVisible(self.items.count() == 0)
        self.update_selection()

    def selected(self) -> str | None:
        item = self.items.currentItem()
        return item.text().split()[0] if item else None

    def save(self) -> None:
        project, full, tasks = self.window.project, self.full.isChecked(), self.window.tasks

        def done(result):
            self.refresh()
            self.window.log(f"{result['name']} créée ({result['entries']} éléments)")
            if result["skipped_links"]:
                self.window.log("Liens non archivés : " + ", ".join(result["skipped_links"]))

        tasks.run(
            "Sauvegarde",
            lambda: backup.create_backup(
                project, full=full, progress=tasks.progress, cancel=tasks.cancel
            ),
            done,
        )

    def verify(self) -> None:
        if name := self.selected():
            project = self.window.project
            self.window.tasks.run(
                f"Vérification de {name}", lambda: backup.verify_backup(project, name)
            )

    def compare(self) -> None:
        if name := self.selected():
            project = self.window.project

            def done(diff):
                for key, label in (
                    ("added", "Ajoutés"),
                    ("modified", "Modifiés"),
                    ("removed", "Supprimés"),
                ):
                    self.window.log(f"{label} ({len(diff[key])}) : {', '.join(diff[key][:100])}")

            self.window.tasks.run(
                f"Comparaison avec {name}", lambda: backup.compare_backups(project, name), done
            )

    def restore(self) -> None:
        name = self.selected()
        if not name or not confirm(
            self,
            "Restaurer",
            f"Remplacer source/ par {name} ?\nUne sauvegarde de sécurité sera créée avant.",
        ):
            return
        self.window.stop_server()
        project = self.window.project

        def done(result):
            self.refresh()
            self.window.log(f"Restauré. État précédent : {result['safety_backup']}")
            if result["leftover"]:
                self.window.log(f"Éléments non replacés, conservés dans {result['leftover']}")

        self.window.tasks.run("Restauration", lambda: backup.restore_backup(project, name), done)

    def delete(self) -> None:
        name = self.selected()
        if name and confirm(self, "Supprimer", f"Supprimer définitivement {name} ?"):
            backup.delete_backup(self.window.project, name)
            self.refresh()
