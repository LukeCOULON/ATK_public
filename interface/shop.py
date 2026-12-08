"""Catalogue de scripts externes pour le projet actif."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from core import shop

from .design import Button, card, heading, label


class ShopTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        heading(layout, "Shop", "Ajoutez des outils GitHub aux sources de votre projet.")
        layout.addWidget(label(
            "Les scripts sont copiés dans source/. Les fichiers existants sont conservés. "
            "Le lancement des outils reste à votre initiative.", "muted"
        ))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher un outil…")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Rechercher dans le shop")
        self.search.textChanged.connect(self.filter_items)
        layout.addWidget(self.search)
        self.cards = {}
        self.install_buttons = {}
        self.status_labels = {}
        for item in shop.CATALOG:
            frame, content = card()
            content.addWidget(label(item.title, "title"))
            content.addWidget(label(item.repository, "muted"))
            content.addWidget(label(item.description))
            content.addWidget(label(item.requirements, "muted"))
            content.addWidget(label("Fichiers : " + ", ".join(item.roots), "muted"))
            content.addWidget(label("Depuis source/ : " + item.command, "muted"))
            status = label("Disponible", "status")
            content.addWidget(status)
            row = QHBoxLayout()
            github = Button("Voir sur GitHub")
            github.clicked.connect(
                lambda checked=False, url=item.url: QDesktopServices.openUrl(QUrl(url))
            )
            row.addWidget(github)
            row.addStretch()
            install = Button("Installer", primary=True)
            install.setAccessibleName(f"Installer {item.title}")
            install.clicked.connect(lambda checked=False, selected=item: self.install(selected))
            row.addWidget(install)
            content.addLayout(row)
            self.cards[item.id] = frame
            self.install_buttons[item.id] = install
            self.status_labels[item.id] = status
            layout.addWidget(frame)
        self.empty = label("Aucun outil ne correspond à la recherche.", "muted")
        self.empty.hide()
        layout.addWidget(self.empty)
        footer = QHBoxLayout()
        folder = Button("Ouvrir source/")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.window.project.source))
        ))
        footer.addWidget(folder)
        footer.addStretch()
        self.cancel = Button("Annuler l’installation")
        self.cancel.clicked.connect(self.window.tasks.cancel.set)
        self.cancel.hide()
        footer.addWidget(self.cancel)
        layout.addLayout(footer)
        layout.addStretch()
        self.installing = None
        self.window.bus.progress.connect(self.progress_changed)
        self.refresh()

    def filter_items(self, text):
        visible = 0
        for item in shop.CATALOG:
            match = text.casefold() in f"{item.title} {item.repository} {item.description}".casefold()
            self.cards[item.id].setVisible(match)
            visible += match
        self.empty.setVisible(not visible)

    def refresh(self):
        for item in shop.CATALOG:
            status, available = shop.installation_status(self.window.project, item)
            active = self.installing == item.id
            self.status_labels[item.id].setText("Installation en cours…" if active else status)
            button = self.install_buttons[item.id]
            button.setEnabled(available and not self.window.tasks.busy)
            button.setText("Installé" if status.startswith("Installé") else "Installer")

    def progress_changed(self, value):
        if value == 100:
            self.installing = None
        self.cancel.setVisible(self.installing is not None)
        self.refresh()

    def install(self, item):
        if self.window.tasks.busy:
            return
        project = self.window.project
        self.installing = item.id

        def done(result):
            self.window.log(
                f"✔ {item.title} installé dans {project.source} "
                f"(révision {result['commit'][:8]})."
            )
            self.refresh()

        self.window.tasks.run(
            f"Installation de {item.title}",
            lambda: shop.install(project, item, cancel=self.window.tasks.cancel),
            done,
        )
