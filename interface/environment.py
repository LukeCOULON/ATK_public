"""Onglet Environnement."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QListWidget,
    QVBoxLayout,
    QWidget,
)

from core import dependencies, environment

from .common import confirm
from .design import Button as QPushButton
from .design import ComboBox as QComboBox
from .design import heading, label


class ReadSignals(QObject):
    ready = Signal(object, object)


class EnvironmentRead(QRunnable):
    """Only data is collected in the pool; widgets remain on the GUI thread."""

    def __init__(self, project, detect):
        super().__init__()
        self.project, self.detect = project, detect
        self.signals = ReadSignals()

    def run(self):
        try:
            data = (
                environment.venv_status(self.project),
                dependencies.check_dependencies(self.project),
                dependencies.list_dependencies(self.project),
                environment.detect_pythons() if self.detect else None,
            )
            self.signals.ready.emit(data, None)
        except Exception as exc:  # noqa: BLE001 - delivered to the UI
            self.signals.ready.emit(None, str(exc))


class EnvironmentTab(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        heading(
            layout,
            "Environnement Python",
            "Un environnement isolé et des dépendances sous contrôle.",
        )
        self.status = label("", "status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.python = QComboBox()
        self.python.setMaximumWidth(540)
        layout.addWidget(self.python)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(2, 1)
        buttons = (
            ("Configurer automatiquement…", self.auto),
            ("Créer le venv", self.create),
            ("Recréer…", self.recreate),
            ("Installer…", self.install),
            ("Mettre à jour…", self.upgrade),
            ("Vérifier les conflits", self.conflicts),
            ("Générer requirements.txt…", self.generate),
        )
        for index, (text, slot) in enumerate(buttons):
            button = QPushButton(text, primary=index == 0)
            button.clicked.connect(slot)
            grid.addWidget(button, index // 2, index % 2, Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(grid)
        layout.addWidget(label("PAQUETS INSTALLÉS", "eyebrow"))
        self.packages = QListWidget()
        layout.addWidget(self.packages, 1)
        self._reading = False
        self._refresh_again = False
        self._detected = False

    def refresh(self) -> None:
        if self._reading:
            self._refresh_again = True
            return
        self._reading = True
        self.status.setText("Analyse de l’environnement…")
        self._reader = EnvironmentRead(self.window.project, not self._detected)
        self._reader.signals.ready.connect(self._render)
        QThreadPool.globalInstance().start(self._reader)

    def _render(self, data, error):
        self._reading = False
        if error:
            self.status.setText("Analyse impossible : " + error)
            self._refresh_again = False
            return
        status, check, packages, pythons = data
        if pythons is not None:
            selected = self.python.currentData()
            self.python.clear()
            for item in pythons:
                self.python.addItem(f"Python {item['version']} — {item['path']}", item["path"])
            if selected and self.python.findData(selected) >= 0:
                self.python.setCurrentIndex(self.python.findData(selected))
            self._detected = True
        if not check["requirements"]:
            sync = "requirements.txt absent"
        elif check["synchronized"]:
            sync = "dépendances synchronisées"
        else:
            sync = (
                f"{len(check['missing'])} manquante(s), "
                f"{len(check['mismatched'])} version(s) incorrecte(s)"
            )
        if check["unchecked"]:
            sync += f", {len(check['unchecked'])} ligne(s) non vérifiée(s)"
        venv = f"venv Python {status['python_version']}" if status["valid"] else "aucun venv valide"
        self.status.setText(f"{venv} — {sync}")
        self.packages.clear()
        self.packages.addItems([f"{d['name']} {d['version']}" for d in packages])

        if not packages:
            self.packages.setToolTip("Aucun paquet installé dans cet environnement.")
        if self._refresh_again:
            self._refresh_again = False
            self.refresh()

    def _run(self, label, work) -> None:
        def done(result):
            if isinstance(result, dict) and result.get("ok") is False:
                self.window.log(result.get("output") or "Échec (voir la console).")
            self.refresh()

        self.window.tasks.run(label, work, done)

    def create(self, recreate: bool = False) -> None:
        project, python = self.window.project, self.python.currentData()
        self._run(
            "Création du venv",
            lambda: environment.create_venv(
                project, python, recreate=recreate, output=self.window.bus.log.emit
            ),
        )

    def recreate(self) -> None:
        if confirm(self, "Recréer", "Supprimer source/.venv puis le recréer ?"):
            self.create(recreate=True)

    def install(self, upgrade: bool = False) -> None:
        if not confirm(
            self,
            "Dépendances",
            "Installer requirements.txt dans le venv ?\n"
            "L'installation de paquets exécute du code tiers.",
        ):
            return
        project = self.window.project
        self._run(
            "Installation",
            lambda: dependencies.install_dependencies(
                project, upgrade=upgrade, output=self.window.bus.log.emit
            ),
        )

    def upgrade(self) -> None:
        self.install(upgrade=True)

    def conflicts(self) -> None:
        project = self.window.project

        def done(result):
            self.window.log(result["output"])

        self.window.tasks.run("pip check", lambda: dependencies.check_conflicts(project), done)

    def generate(self) -> None:
        if confirm(
            self,
            "Générer",
            "Remplacer requirements.txt par « pip freeze » ?\n"
            "L'ancien fichier sera conservé dans ATK_core/reports/.",
        ):
            project = self.window.project
            self._run("Génération", lambda: dependencies.generate_requirements(project))

    def auto(self):
        if not confirm(
            self,
            "Configuration",
            "Créer le venv si nécessaire et installer les dépendances ? Les paquets peuvent exécuter du code tiers.",
        ):
            return
        project, python = self.window.project, self.python.currentData()

        def work():
            if not environment.venv_status(project)["valid"]:
                result = environment.create_venv(project, python, output=self.window.bus.log.emit)
                if result.get("ok") is False:
                    return result
            if (project.source / "requirements.txt").is_file():
                return dependencies.install_dependencies(project, output=self.window.bus.log.emit)
            return {"ok": True}

        self._run("Configuration automatique", work)
