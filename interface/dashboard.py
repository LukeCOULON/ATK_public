"""Fenêtre principale : accueil, tableau de bord et console."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QFile, QSettings, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtWidgets import (
    QFileDialog as NativeFileDialog,
)

from core import __version__, updater
from core import backup as backup_core
from core.installation import create_shortcut, schedule_relocation
from core.project import (
    DEFAULT_EXCLUSIONS,
    Project,
    ProjectError,
    atk_home,
    create_project,
    import_project,
    list_projects,
    open_project,
    scan_import,
)
from core.project_locations import (
    discover_locations,
    locations_file,
    remember_locations,
)
from core.project_management import forget_project, move_project

from .backup import BackupTab
from .common import Bus, Tasks, confirm
from .common import InputDialog as QInputDialog
from .design import Button, Stack, Toast, apply_theme, card, icon, label
from .environment import EnvironmentTab
from .mcp import McpTab
from .settings import SettingsTab
from .shop import ShopTab

TREE = "{home}/<nom>/\n├── source/\n├── Backup/\n├── Mcp/\n└── ATK_core/"


class MainBus(Bus):
    request = Signal(str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"ATK — ARLU Dev Tools Kits {__version__}")
        self.resize(1200, 850)
        self.setMinimumSize(820, 650)
        self.preferences = QSettings("ARLU", "ATK")
        theme = self.preferences.value("appearance", "light")
        apply_theme(QApplication.instance(), theme if theme in ("light", "dark") else "light")
        self.project: Project | None = None
        self.bus = MainBus()
        self.tasks = Tasks(self.bus, self)
        self.auto_backup_timer = QTimer(self)
        self.auto_backup_timer.setInterval(30_000)
        self.auto_backup_timer.timeout.connect(self.check_auto_backup)
        self.auto_backup_due = None
        self.pages = Stack()
        self.dashboard: QWidget | None = None
        self.console = QPlainTextEdit(readOnly=True)
        self.console.setPlaceholderText("Les opérations et leurs résultats apparaîtront ici.")
        self.console.setMaximumBlockCount(5000)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.bus.log.connect(self.console.appendPlainText)
        self.bus.progress.connect(self._progress)

        shell = QWidget()
        shell.setObjectName("shell")
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(194)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 24, 14, 16)
        side.setSpacing(8)
        side.addWidget(label("ATK", "brand"))
        side.addWidget(label("ARLU · Developer tools", "muted"))
        side.addSpacing(28)
        side.addWidget(label("ESPACE DE TRAVAIL", "eyebrow"))
        self.home_button = Button("Projets")
        self.home_button.setProperty("navigation", True)
        self.home_button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.home_button.setToolTip("Revenir aux projets et fermer le projet actif")
        self.home_button.setCheckable(True)
        self.home_button.setChecked(True)
        self.home_button.clicked.connect(self.close_project)
        side.addWidget(self.home_button)
        side.addSpacing(20)
        side.addWidget(label("PROJET ACTIF", "eyebrow"))
        self.project_caption = label("Aucun projet ouvert", "muted")
        side.addWidget(self.project_caption)
        self.nav = []
        for index, title in enumerate(
            ("Sauvegardes", "Environnement", "Serveur MCP", "Paramètres", "Shop")
        ):
            button = Button(title)
            button.setProperty("navigation", True)
            button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            button.setCheckable(True)
            button.setEnabled(False)
            button.clicked.connect(lambda checked=False, i=index: self.navigate(i))
            self.nav.append(button)
            side.addWidget(button)
        side.addStretch()
        self.theme_button = Button("Passer en thème sombre")
        self.theme_button.clicked.connect(self.toggle_theme)
        side.addWidget(self.theme_button)
        self.update_button = Button("Mise à jour ATK")
        self.update_button.clicked.connect(self.check_update)
        side.addWidget(self.update_button)
        history_button = Button("Historique ATK")
        history_button.clicked.connect(self.show_update_history)
        side.addWidget(history_button)
        shortcut_button = Button("Raccourci Bureau")
        shortcut_button.clicked.connect(self.create_desktop_shortcut)
        side.addWidget(shortcut_button)
        move_install_button = Button("Déplacer ATK")
        move_install_button.clicked.connect(self.move_installation)
        side.addWidget(move_install_button)
        side.addWidget(label(f"ATK {__version__}  /  Espace local", "eyebrow"))
        outer.addWidget(sidebar)

        content = QVBoxLayout()
        content.setSpacing(10)
        self.breadcrumb = label("ESPACE DE TRAVAIL  /  PROJETS", "eyebrow")
        content.addWidget(self.breadcrumb)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.pages)
        bottom = QWidget()
        bottom.setObjectName("activity")
        activity = QVBoxLayout(bottom)
        activity.setContentsMargins(14, 8, 14, 10)
        row = QHBoxLayout()
        self.activity_toggle = Button("Masquer le journal")
        self.activity_toggle.clicked.connect(self.toggle_console)
        row.addWidget(label("ACTIVITÉ", "eyebrow"))
        self.activity_status = label("Prêt", "muted")
        row.addWidget(self.activity_status)
        row.addStretch()
        clear = Button("Effacer")
        clear.clicked.connect(self.console.clear)
        row.addWidget(clear)
        row.addWidget(self.activity_toggle)
        activity.addLayout(row)
        activity.addWidget(self.console)
        activity.addWidget(self.bar)
        self.activity_panel = bottom
        self.splitter.addWidget(bottom)
        self.splitter.setSizes([650, 120])
        content.addWidget(self.splitter, 1)
        outer.addLayout(content, 1)
        self.setCentralWidget(shell)
        self.pages.addWidget(self._home())
        self.update_theme_controls()
        self.toast = Toast(self)
        self.bus.log.connect(self.feedback)

    def feedback(self, text):
        if text.startswith(("✔", "✖", "Paramètres enregistrés")):
            self.toast.notify(text)
        if text.startswith("✖"):
            self.activity_status.setText("Échec · consulter le journal")

    def check_update(self):
        if self.tasks.busy:
            return
        root = Path(__file__).resolve().parent.parent

        def checked(preview):
            changes = preview["changes"]
            if not changes:
                self.log(f"ATK est déjà à jour (version {preview['version']}, {preview['sha'][:8]}).")
                return
            sample = "\n".join(changes[:25])
            if len(changes) > 25:
                sample += f"\n… et {len(changes) - 25} autres fichiers"
            if not confirm(self, "Mise à jour ATK",
                           f"Version actuelle : {preview['local_version']}\n"
                           f"Version GitHub : {preview['version']} ({preview['sha'][:8]})\n\n"
                           f"{len(changes)} fichiers à mettre à jour :\n{sample}\n\n"
                           "Les projets et leurs sauvegardes restent à leur place. "
                           "Redémarrez ATK après la mise à jour."):
                return

            def updated(record):
                self.log(f"✔ ATK mis à jour vers {record['to_version']} "
                         f"({record['to_sha'][:8]}). Redémarrez ATK.")

            self.tasks.run("Mise à jour ATK", lambda: updater.apply(root, preview), updated)

        self.tasks.run("Recherche de mise à jour ATK", lambda: updater.check(root), checked)

    def show_update_history(self):
        from .common import MessageBox

        root = Path(__file__).resolve().parent.parent
        try:
            records = updater.history(root)
            lines = [
                f"{item['date']} · {item['from_version']} → {item['to_version']} "
                f"({item['to_sha'][:8]}) · {len(item['files'])} fichiers"
                for item in reversed(records[-20:])
            ]
            MessageBox.information(self, "Mises à jour ATK", "\n".join(lines) if lines else
                                   "Aucune mise à jour enregistrée.")
        except (OSError, ValueError, ProjectError) as exc:
            self.log(f"✖ Journal des mises à jour illisible : {exc}")

    def create_desktop_shortcut(self):
        root = Path(__file__).resolve().parent.parent
        desktop = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
        try:
            path = create_shortcut(root, Path(desktop))
            self.log(f"✔ Raccourci créé : {path}")
        except (OSError, ValueError, ProjectError) as exc:
            self.log(f"✖ Raccourci impossible : {exc}")

    def move_installation(self):
        if self.tasks.busy:
            self.log("Attendez la fin de l’opération en cours.")
            return
        root = Path(__file__).resolve().parent.parent
        folder = NativeFileDialog.getExistingDirectory(
            self, "Déplacer l’installation ATK vers…", str(root.parent)
        )
        if not folder:
            return
        target = Path(folder) / root.name
        if not confirm(self, "Déplacer ATK",
                       f"Déplacer toute l’installation vers {target} ?\n"
                       "ATK va se fermer. Son environnement Python sera recréé au prochain lancement."):
            return
        try:
            target = schedule_relocation(root, Path(folder))
            self.log(f"Déplacement planifié vers {target}. Fermeture d’ATK…")
            self.stop_server()
            QApplication.instance().quit()
        except (OSError, ValueError, ProjectError) as exc:
            self.log(f"✖ Déplacement impossible : {exc}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "toast"):
            self.toast.reposition()

    def update_theme_controls(self):
        dark = QApplication.instance().atk_theme == "dark"
        self.theme_button.setText("Thème sombre" if dark else "Thème clair")
        self.theme_button.setToolTip("Basculer entre le thème clair et le thème sombre")
        self.theme_button.setIcon(icon("theme"))
        self.home_button.setIcon(icon("projects"))
        for button, name in zip(self.nav, ("backup", "environment", "mcp", "settings", "shop")):
            button.setIcon(icon(name))

    def toggle_theme(self):
        theme = "light" if QApplication.instance().atk_theme == "dark" else "dark"
        apply_theme(QApplication.instance(), theme)
        self.preferences.setValue("appearance", theme)
        self.update_theme_controls()

    def toggle_console(self):
        visible = not self.console.isHidden()
        self.console.setVisible(not visible)
        self.activity_toggle.setText("Afficher le journal" if visible else "Masquer le journal")
        self.activity_panel.setMaximumHeight(64 if visible else 16777215)
        if not visible:
            self.splitter.setSizes([600, 170])

    def navigate(self, index):
        if self.dashboard is None:
            return
        self.tabs.setCurrentIndex(index)
        self.sync_navigation(index)

    def sync_navigation(self, index):
        self.home_button.setChecked(False)
        for i, button in enumerate(self.nav):
            button.setChecked(i == index)
        self.breadcrumb.setText("PROJET  /  " + self.nav[index].text().upper())

    def log(self, text: str) -> None:
        self.bus.log.emit(text)

    def _progress(self, value: int) -> None:
        self.bar.setVisible(value < 100)
        self.activity_status.setText(
            "Opération en cours…"
            if value < 0
            else "Terminé"
            if value == 100
            else f"Progression · {value} %"
        )
        self.bar.setRange(0, 0 if value < 0 else 100)
        if value >= 0:
            self.bar.setValue(value)
        self.cancel_import.setEnabled(value < 100)
        self.cancel_import.setVisible(value < 100)

    def _home(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 26, 28, 20)
        layout.setSpacing(18)
        layout.addWidget(label("Votre atelier de développement", "hero"))
        layout.addWidget(label("Tous vos projets. Un environnement maîtrisé.", "muted"))
        intro, intro_layout = card()
        intro_layout.addWidget(label("Démarrer un projet", "title"))
        intro_layout.addWidget(
            label(
                "Créez un espace de travail ou ajoutez un dossier existant.",
                "muted",
            )
        )
        row = QGridLayout()
        for index, (text, slot) in enumerate(
            (
                ("Créer un projet", self.create),
                ("Importer un dossier", self.load),
                ("Ouvrir un autre dossier", self.browse),
            )
        ):
            button = Button(text, primary=index == 0)
            button.clicked.connect(slot)
            row.addWidget(button, 0, index)
        self.cancel_import = Button("Annuler l’importation")
        self.cancel_import.setEnabled(False)
        self.cancel_import.clicked.connect(self.tasks.cancel.set)
        self.cancel_import.hide()
        row.addWidget(self.cancel_import, 1, 0, 1, 2)
        row.setColumnStretch(3, 1)
        intro_layout.addLayout(row)
        layout.addWidget(intro)
        tools = QHBoxLayout()
        tools.addWidget(label("VOS PROJETS", "eyebrow"))
        tools.addStretch()
        search = self.project_search = QLineEdit()
        search.setPlaceholderText("Rechercher un projet…")
        search.setMaximumWidth(260)
        search.setClearButtonEnabled(True)
        search.setAccessibleName("Rechercher un projet")
        search.textChanged.connect(self.filter_projects)
        tools.addWidget(search)
        layout.addLayout(tools)
        self.projects = QListWidget()
        self.projects.setSpacing(4)
        self.projects.itemActivated.connect(self.open_item)
        layout.addWidget(self.projects, 1)
        self.empty_projects = label(
            "Aucun projet pour le moment. Créez ou importez votre premier projet.", "muted"
        )
        self.empty_projects.setVisible(self.projects.count() == 0)
        layout.addWidget(self.empty_projects)
        footer = QHBoxLayout()
        location = label(str(atk_home()), "muted")
        location.setToolTip(TREE.format(home=atk_home()))
        footer.addWidget(location, 1)
        self.open_button = Button("Ouvrir le projet", primary=True)
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(
            lambda: (
                self.open(self.projects.currentItem().data(Qt.ItemDataRole.UserRole))
                if self.projects.currentItem()
                else None
            )
        )
        self.projects.itemSelectionChanged.connect(
            lambda: self.open_button.setEnabled(bool(self.projects.selectedItems()))
        )
        footer.addWidget(self.open_button)
        for title, action in (("Afficher", self.reveal_project),
                              ("Déplacer", self.move_selected_project),
                              ("Supprimer", self.trash_selected_project)):
            button = Button(title)
            button.clicked.connect(action)
            self.projects.itemSelectionChanged.connect(
                lambda b=button: b.setEnabled(bool(self.projects.selectedItems()))
            )
            button.setEnabled(False)
            footer.addWidget(button)
        layout.addLayout(footer)
        self.reload_projects()
        return self.scroll_page(page)

    def open_item(self, item):
        self.open(item.data(Qt.ItemDataRole.UserRole))

    def selected_project_path(self):
        item = self.projects.currentItem()
        return Path(item.data(Qt.ItemDataRole.UserRole)) if item and item.isSelected() else None

    def reveal_project(self):
        if path := self.selected_project_path():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def move_selected_project(self):
        path = self.selected_project_path()
        if not path or self.tasks.busy:
            return
        destination = NativeFileDialog.getExistingDirectory(self, "Déplacer le projet vers…", str(path.parent))
        if not destination:
            return
        try:
            moved = move_project(open_project(path), Path(destination))
            self.reload_projects()
            self.log(f"Projet déplacé : {moved.root}")
        except (OSError, ValueError, ProjectError) as exc:
            self.log(f"✖ Déplacement impossible : {exc}")

    def trash_selected_project(self):
        path = self.selected_project_path()
        if not path or self.tasks.busy or not confirm(
            self, "Supprimer le projet", f"Déplacer « {path.name} » vers la corbeille ?"
        ):
            return
        try:
            project = open_project(path)
            if not QFile.moveToTrash(str(path)):
                raise OSError("La corbeille du système est indisponible.")
            forget_project(project)
            self.reload_projects()
            self.log(f"Projet déplacé vers la corbeille : {path.name}")
        except (OSError, ValueError, ProjectError) as exc:
            self.log(f"✖ Suppression impossible : {exc}")

    def reload_projects(self):
        self.projects.clear()
        try:
            paths = discover_locations()
        except (OSError, UnicodeError) as exc:
            self.log(f"Lecture des emplacements impossible : {exc}")
            paths = [(atk_home() / name).absolute() for name in list_projects()]
        try:
            remember_locations(paths)
        except (OSError, UnicodeError, ValueError) as exc:
            self.log(f"Enregistrement des emplacements impossible : {exc}")
        for path in paths:
            available = (path / "ATK_core" / "project.json").is_file()
            item = QListWidgetItem(f"{path.name}  ·  {path.parent}")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            if not available:
                item.setText(item.text() + "  —  indisponible")
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.projects.addItem(item)
        self.projects.setToolTip(f"Emplacements enregistrés dans {locations_file()}")
        self.filter_projects(self.project_search.text())

    @staticmethod
    def scroll_page(page):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        return scroll

    def filter_projects(self, text):
        for index in range(self.projects.count()):
            item = self.projects.item(index)
            item.setHidden(text.casefold() not in (item.text() + " " + item.toolTip()).casefold())
        visible = any(not self.projects.item(i).isHidden() for i in range(self.projects.count()))
        self.empty_projects.setText(
            "Aucun projet ne correspond à la recherche."
            if text
            else "Aucun projet pour le moment. Créez ou importez votre premier projet."
        )
        self.empty_projects.setVisible(not visible)

    def _guard(self, action):
        if self.tasks.busy:
            self.log("Attendez la fin de l'opération en cours.")
            return
        try:
            self.show_project(action())
        except Exception as exc:  # noqa: BLE001 - displayed at the GUI boundary
            self.log(f"✖ {exc}")
            from .common import MessageBox

            MessageBox.critical(self, "Impossible d’ouvrir le projet", str(exc))

    def create(self) -> None:
        name, ok = QInputDialog.getText(self, "Créer", "Nom du projet :")
        if ok:
            self._guard(lambda: create_project(name))

    def open(self, name: str) -> None:
        self._guard(lambda: open_project(name))

    def browse(self) -> None:
        if folder := NativeFileDialog.getExistingDirectory(self, "Projet ATK", str(atk_home())):
            self.open(folder)

    def load(self) -> None:
        folder = NativeFileDialog.getExistingDirectory(self, "Dossier à importer")
        if not folder:
            return
        name, ok = QInputDialog.getText(self, "Importer", "Nom du projet :", text=Path(folder).name)
        if not ok:
            return
        exclude = confirm(
            self,
            "Exclusions",
            "Exclure les caches et dépendances ?\n" + ", ".join(DEFAULT_EXCLUSIONS),
        )
        patterns = DEFAULT_EXCLUSIONS if exclude else [".venv"]  # un venv ne se copie pas

        def scanned(result):
            entries, skipped, size = result
            if not confirm(
                self,
                "Importer",
                f"{len(entries)} éléments, "
                f"{size / 1_000_000:.1f} Mo ; {len(skipped)} lien(s) ignoré(s). "
                "Continuer ?",
            ):
                return

            def done(imported):
                project, ignored = imported
                if ignored:
                    self.log("Ignorés : " + ", ".join(ignored))
                self.show_project(project)
                if (project.source / "requirements.txt").is_file():
                    self.tabs.setCurrentWidget(self.tab_views[self.environment])
                    self.log("requirements.txt détecté : créez le venv puis installez.")

            self.tasks.run(
                "Importation",
                lambda: import_project(
                    folder,
                    name,
                    exclusions=patterns,
                    progress=self.tasks.progress,
                    cancel=self.tasks.cancel,
                ),
                done,
            )

        self.tasks.run("Analyse du dossier", lambda: scan_import(Path(folder), patterns), scanned)

    def show_project(self, project: Project) -> None:
        if self.dashboard is not None:
            self.close_project()
            if self.dashboard is not None:
                return
        self.project = project
        self.schedule_auto_backup()
        try:
            remember_locations([project.root])
        except (OSError, UnicodeError, ValueError) as exc:
            self.log(f"Projet ouvert, mais son emplacement n’a pas pu être enregistré : {exc}")
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = Stack()
        self.backup = BackupTab(self)
        self.environment = EnvironmentTab(self)
        self.mcp = McpTab(self)
        self.settings = SettingsTab(self)
        self.shop = ShopTab(self)
        self.tab_views = {}
        for tab in (self.backup, self.environment, self.mcp, self.settings, self.shop):
            self.tab_views[tab] = self.scroll_page(tab)
            self.tabs.addWidget(self.tab_views[tab])
        self.tabs.currentChanged.connect(
            lambda index: (self._refresh(), self.sync_navigation(index))
        )
        layout.addWidget(self.tabs)
        self.dashboard = page
        self.pages.addWidget(page)
        self.pages.setCurrentWidget(page)
        self.project_caption.setText(project.name)
        self.project_caption.setToolTip(str(project.root))
        for button in self.nav:
            button.setEnabled(True)
        self.navigate(0)
        for tab in (self.backup, self.environment, self.settings):
            tab.refresh()
        self.log(f"Projet ouvert : {project.root}")

    def _refresh(self) -> None:
        tab = self.tabs.currentWidget().widget()
        if tab in (self.backup, self.environment, self.shop):
            tab.refresh()

    def schedule_auto_backup(self):
        self.auto_backup_timer.stop()
        self.auto_backup_due = None
        if self.project and self.project.settings()["auto_backup"]:
            minutes = max(1, int(self.project.settings()["auto_backup_minutes"]))
            self.auto_backup_due = time.monotonic() + minutes * 60
            self.auto_backup_timer.start()

    def check_auto_backup(self):
        if self.project is None or self.auto_backup_due is None:
            return
        if time.monotonic() < self.auto_backup_due or self.tasks.busy:
            return
        project = self.project
        self.auto_backup_due = time.monotonic() + max(
            1, int(project.settings()["auto_backup_minutes"])
        ) * 60

        def done(result):
            if self.project == project and self.dashboard:
                self.backup.refresh()
            self.log(f"Sauvegarde automatique créée : {result['name']}")

        self.tasks.run("Sauvegarde automatique", lambda: backup_core.create_backup(project), done)

    def stop_server(self) -> None:
        if self.dashboard:
            self.mcp.stop()

    def close_project(self) -> None:
        if self.tasks.busy:
            self.log("Attendez la fin de l'opération en cours.")
            if self.dashboard is not None:
                self.sync_navigation(self.tabs.currentIndex())
            else:
                self.home_button.setChecked(True)
            return
        if self.dashboard is None:
            self.home_button.setChecked(True)
            return
        self.stop_server()
        self.auto_backup_timer.stop()
        self.auto_backup_due = None
        self.pages.setCurrentIndex(0)
        self.pages.removeWidget(self.dashboard)
        self.dashboard.deleteLater()
        self.dashboard = self.project = None
        self.reload_projects()
        self.project_search.clear()
        self.filter_projects("")
        self.project_caption.setText("Aucun projet ouvert")
        self.breadcrumb.setText("ESPACE DE TRAVAIL  /  PROJETS")
        self.home_button.setChecked(True)
        for button in self.nav:
            button.setChecked(False)
            button.setEnabled(False)

    def closeEvent(self, event) -> None:
        if self.tasks.busy and not confirm(
            self, "Quitter", "Une opération est en cours. Quitter ?"
        ):
            event.ignore()
            return
        self.stop_server()
        event.accept()


def run() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()
