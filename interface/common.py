"""Exécution en arrière-plan et dialogues communs."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from shiboken6 import isValid


class Bus(QObject):
    """Relaie les messages des threads vers l'interface."""

    log = Signal(str)
    progress = Signal(int)
    finished = Signal(object, object, object)  # rappel, résultat, erreur
    confirm = Signal(str, object)


class Tasks:
    """Lance une opération longue à la fois, hors du thread graphique."""

    def __init__(self, bus: Bus, window: QWidget):
        self.bus, self.window = bus, window
        self.busy = False
        self.cancel = threading.Event()
        bus.finished.connect(self._finished)
        bus.confirm.connect(self._ask)

    def run(
        self, label: str, work: Callable[[], object], done: Callable[[object], None] | None = None
    ) -> None:
        if self.busy:
            MessageBox.information(self.window, "ATK", "Une opération est déjà en cours.")
            return
        self.busy = True
        self.cancel.clear()
        self.bus.log.emit(f"▶ {label}")
        self.bus.progress.emit(-1)

        def target():
            try:
                self.bus.finished.emit(done, work(), None)
            except Exception as exc:  # noqa: BLE001 - displayed at the GUI boundary
                self.bus.finished.emit(done, None, exc)

        threading.Thread(target=target, daemon=True).start()

    def progress(self, done: int, total: int, _name: str = "") -> None:
        self.bus.progress.emit(int(done * 100 / total) if total else 100)

    def _finished(self, done, result, error) -> None:
        self.busy = False
        self.bus.progress.emit(100)
        if error is not None:
            self.bus.log.emit(f"✖ {error}")
            MessageBox.critical(self.window, "ATK", str(error))
            return
        self.bus.log.emit("✔ Terminé")
        if done:
            done(result)

    # -- Confirmation demandée depuis le serveur MCP -----------------------
    def ask_from_thread(self, tool: str, arguments: dict) -> bool:
        request = {"event": threading.Event(), "answer": False, "arguments": arguments}
        self.bus.confirm.emit(tool, request)
        if not request["event"].wait(timeout=120):
            request["expired"] = True
            return False
        return request["answer"]

    def _ask(self, tool: str, request: dict) -> None:
        if request.get("expired"):
            return
        answer = confirm(
            self.window,
            "Demande de l'agent",
            f"Autoriser « {tool} » ?\n\nParamètres : {request['arguments']}",
        )
        request["answer"] = answer and not request.get("expired")
        request["event"].set()


def confirm(parent: QWidget, title: str, text: str) -> bool:
    return MessageBox.show(parent, title, text, question=True)


class InlineDialog(QWidget):
    """Modal child surface, with a local event loop for existing synchronous callers.

    No native window is created. The overlay intercepts input, traps keyboard
    focus and follows its host when resized. Nested confirmations restore the
    previous surface instead of re-enabling the underlying application.
    """

    def __init__(self, parent, title, width=500, height=300):
        # Pages store their main window in a `window` attribute, masking Qt's method.
        host = QWidget.window(parent)
        super().__init__(host)
        from .design import card

        self.host = host
        self.setObjectName("dialogOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet("QWidget#dialogOverlay { background: rgba(8, 16, 32, 110); }")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        self.panel, self.content = card(self)
        self.panel.setAccessibleName(title)
        self.preferred_size = (width, height)
        self._loop = QEventLoop(self)
        self._accepted = False
        self._done = False
        self._previous_focus = None
        self._previous_overlay = None
        self.hide()

    def _layout(self):
        self.setGeometry(self.host.rect())
        width = min(self.preferred_size[0], self.width() - 48)
        height = min(
            max(self.preferred_size[1], self.panel.minimumSizeHint().height()), self.height() - 48
        )
        self.panel.setGeometry(
            (self.width() - width) // 2, (self.height() - height) // 2, width, height
        )

    def eventFilter(self, watched, event):
        if watched is self.host and event.type() == QEvent.Type.Resize:
            self._layout()
        if getattr(self.host, "active_overlay", None) is not self:
            return False
        if watched is self.host and event.type() == QEvent.Type.Close:
            self.reject()
            event.ignore()
            return True
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                focused = QApplication.focusWidget()
                if isinstance(focused, QPushButton) and self.isAncestorOf(focused):
                    focused.click()
                    return True
            if event.key() == Qt.Key.Key_Escape:
                self.reject()
                return True
            if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                forward = event.key() == Qt.Key.Key_Tab and not (
                    event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                )
                self.focusNextPrevChild(forward)
                return True
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return False

    def focusNextPrevChild(self, forward):
        widgets = [
            w
            for w in self.panel.findChildren(QWidget)
            if w.isVisible() and w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus
        ]
        if not widgets:
            self.setFocus()
            return True
        current = QApplication.focusWidget()
        index = widgets.index(current) if current in widgets else (-1 if forward else 0)
        widgets[(index + (1 if forward else -1)) % len(widgets)].setFocus()
        return True

    def exec(self, focus=None):
        from .design import animate_dialog

        self._previous_focus = QApplication.focusWidget()
        self._previous_overlay = getattr(self.host, "active_overlay", None)
        self.host.active_overlay = self
        underlying = self._previous_overlay or self.host.centralWidget()
        was_enabled = underlying.isEnabled()
        underlying.setEnabled(False)
        QApplication.instance().installEventFilter(self)
        self._layout()
        self.show()
        self.raise_()
        (focus or self).setFocus()
        animate_dialog(self.panel)
        try:
            self._loop.exec()
        finally:
            QApplication.instance().removeEventFilter(self)
            self.hide()
            self.host.active_overlay = self._previous_overlay
            underlying.setEnabled(was_enabled)
            if (
                self._previous_focus
                and isValid(self._previous_focus)
                and self._previous_focus.isVisible()
            ):
                self._previous_focus.setFocus()
        return self._accepted

    def accept(self):
        self._finish(True)

    def reject(self):
        self._finish(False)

    def _finish(self, accepted):
        if not self._done:
            self._done = True
            self._accepted = accepted
            self._loop.quit()


class MessageBox:
    """Messages and confirmations embedded in the main window."""

    @staticmethod
    def show(parent, title, text, *, question=False):
        from PySide6.QtWidgets import QHBoxLayout, QScrollArea

        from .design import Button, label

        dialog = InlineDialog(parent, title)
        layout = dialog.content
        layout.addWidget(label(title, "title"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = label(text)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        row = QHBoxLayout()
        row.addStretch()
        if question:
            no = Button("Annuler")
            no.clicked.connect(dialog.reject)
            row.addWidget(no)
        yes = Button(
            "Autoriser" if title == "Demande de l'agent" else "Confirmer" if question else "Fermer",
            primary=True,
        )
        yes.clicked.connect(dialog.accept)
        row.addWidget(yes)
        layout.addLayout(row)
        result = dialog.exec(no if question else yes)
        dialog.deleteLater()
        return result

    @staticmethod
    def information(parent, title, text):
        return MessageBox.show(parent, title, text)

    critical = information


class InputDialog:
    @staticmethod
    def getText(parent, title, prompt, text=""):
        from PySide6.QtWidgets import QHBoxLayout, QLineEdit

        from .design import Button, label

        dialog = InlineDialog(parent, title, height=240)
        layout = dialog.content
        layout.addWidget(label(title, "title"))
        caption = label(prompt)
        layout.addWidget(caption)
        field = QLineEdit(text)
        caption.setBuddy(field)
        field.setAccessibleName(prompt)
        field.selectAll()
        layout.addWidget(field)
        row = QHBoxLayout()
        row.addStretch()
        cancel = Button("Annuler")
        cancel.clicked.connect(dialog.reject)
        row.addWidget(cancel)
        accept = Button("Continuer", primary=True)
        accept.setEnabled(bool(text.strip()))
        field.textChanged.connect(lambda value: accept.setEnabled(bool(value.strip())))
        field.returnPressed.connect(accept.click)
        accept.clicked.connect(dialog.accept)
        row.addWidget(accept)
        layout.addLayout(row)
        ok = dialog.exec(field)
        value = field.text()
        dialog.deleteLater()
        return value, ok


class DirectoryDialog:
    @staticmethod
    def getExistingDirectory(parent, title, directory=""):
        from pathlib import Path

        from PySide6.QtCore import QDir
        from PySide6.QtWidgets import QFileSystemModel, QHBoxLayout, QLineEdit, QListView

        from .design import Button, label

        dialog = InlineDialog(parent, title, width=740, height=520)
        dialog.content.addWidget(label(title, "title"))
        row = QHBoxLayout()
        home = Button("Dossier personnel")
        up = Button("Dossier parent")
        row.addWidget(home)
        row.addWidget(up)
        row.addStretch()
        new = Button("Nouveau dossier")
        row.addWidget(new)
        dialog.content.addLayout(row)
        path = QLineEdit()
        path.setAccessibleName("Chemin du dossier")
        path.setPlaceholderText("Saisir un chemin puis appuyer sur Entrée")
        dialog.content.addWidget(path)
        model = QFileSystemModel(dialog)
        model.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Hidden)
        model.setRootPath("")
        folders = QListView()
        folders.setAccessibleName("Dossiers")
        folders.setModel(model)
        dialog.content.addWidget(folders, 1)
        error = label("", "muted")
        dialog.content.addWidget(error)
        current = Path.home()
        selected = ""

        def navigate(value):
            nonlocal current
            target = Path(value).expanduser().absolute()
            if not target.is_dir():
                error.setText("Ce dossier n’existe pas ou n’est pas accessible.")
                return
            current = target
            path.setText(str(target))
            folders.setRootIndex(model.index(str(target)))
            folders.clearSelection()
            folders.setCurrentIndex(model.index(-1, -1))
            up.setEnabled(target.parent != target)
            error.setText("")

        def choose():
            nonlocal selected
            target = Path(path.text()).expanduser().absolute()
            indexes = folders.selectionModel().selectedIndexes()
            if target == current and indexes:
                target = Path(model.filePath(indexes[0]))
            if not target.is_dir():
                error.setText("Sélectionnez un dossier existant et accessible.")
                return
            selected = str(target)
            dialog.accept()

        def create_folder():
            name, ok = InputDialog.getText(dialog, "Nouveau dossier", "Nom du dossier :")
            if not ok:
                return
            if name in (".", "..") or not name.strip() or any(c in name for c in ("/", "\\")):
                error.setText("Saisissez un nom de dossier sans séparateur de chemin.")
                return
            try:
                target = current / name
                target.mkdir()
                navigate(str(target))
            except OSError as exc:
                error.setText(str(exc))

        path.returnPressed.connect(lambda: navigate(path.text()))
        folders.doubleClicked.connect(lambda index: navigate(model.filePath(index)))
        home.clicked.connect(lambda: navigate(str(Path.home())))
        up.clicked.connect(lambda: navigate(str(current.parent)))
        new.clicked.connect(create_folder)
        bottom = QHBoxLayout()
        bottom.addStretch()
        cancel = Button("Annuler")
        cancel.clicked.connect(dialog.reject)
        accept = Button("Sélectionner", primary=True)
        accept.clicked.connect(choose)
        bottom.addWidget(cancel)
        bottom.addWidget(accept)
        dialog.content.addLayout(bottom)
        navigate(directory or str(Path.home()))
        ok = dialog.exec(path)
        dialog.deleteLater()
        return selected if ok else ""
