"""ATK design system: tokens, painted controls and short, interruptible motion.

Glass is rendered inside the application; no platform-specific desktop blur API
is required. Native window chrome retains snapping, resizing and accessibility.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QLabel,
    QListView,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QStyleOptionButton,
    QStyleOptionSpinBox,
    QVBoxLayout,
    QWidget,
)

SPACE = 18
CONTROL_HEIGHT = 32
RADIUS = 8
MOTION = 160
PALETTES = {
    "light": {
        "bg": "#eef1f6",
        "surface": "#ffffff",
        "soft": "#f5f7fb",
        "text": "#202b3d",
        "muted": "#647189",
        "line": "#dbe2ed",
        "accent": "#315ed4",
        "hover": "#e8eefb",
        "selected": "#dce6fc",
        "danger": "#b63e50",
        "glass": "rgba(255,255,255,190)",
    },
    "dark": {
        "bg": "#141a25",
        "surface": "#202938",
        "soft": "#192230",
        "text": "#edf2fb",
        "muted": "#a5b3c9",
        "line": "#354257",
        "accent": "#97b5ff",
        "hover": "#303f58",
        "selected": "#344e77",
        "danger": "#ff9ca9",
        "glass": "rgba(32,41,56,210)",
    },
}


def tokens():
    return PALETTES[getattr(QApplication.instance(), "atk_theme", "light")]


def icon(name: str, color: str | None = None) -> QIcon:
    """Small consistent line icons; no external fonts or raster assets."""
    pix = QPixmap(40, 40)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(
        QPen(
            QColor(color or tokens()["muted"]),
            1.5,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    if name == "projects":
        p.drawRoundedRect(QRectF(3, 5, 14, 12), 2, 2)
        p.drawLine(4, 8, 16, 8)
    elif name == "backup":
        p.drawRoundedRect(QRectF(3, 4, 14, 4), 1, 1)
        p.drawRoundedRect(QRectF(4, 8, 12, 9), 1, 1)
        p.drawLine(8, 11, 12, 11)
    elif name == "environment":
        p.drawLine(7, 5, 3, 10)
        p.drawLine(3, 10, 7, 15)
        p.drawLine(13, 5, 17, 10)
        p.drawLine(17, 10, 13, 15)
        p.drawLine(11, 4, 9, 16)
    elif name == "mcp":
        for y in (4, 12):
            p.drawRoundedRect(QRectF(3, y, 14, 5), 1, 1)
            p.drawPoint(6, y + 2)
    elif name == "settings":
        for x, y in ((5, 7), (10, 13), (15, 8)):
            p.drawLine(x, 3, x, 17)
            p.setBrush(QColor(tokens()["surface"]))
            p.drawEllipse(QRectF(x - 2, y - 2, 4, 4))
    elif name == "shop":
        p.drawRoundedRect(QRectF(3, 7, 14, 10), 2, 2)
        p.drawArc(QRectF(6, 2, 8, 10), 0, 180 * 16)
    elif name == "plus":
        p.drawLine(10, 4, 10, 16)
        p.drawLine(4, 10, 16, 10)
    elif name == "theme":
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(10, 4, 10, 16)
    else:
        p.drawLine(4, 7, 10, 13)
        p.drawLine(10, 13, 16, 7)
    p.end()
    return QIcon(pix)


class Button(QPushButton):
    def __init__(self, text="", parent=None, *, primary=False):
        super().__init__(text, parent)
        self.primary = primary
        self._hover = 0.0
        self.setFixedHeight(CONTROL_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.motion = QPropertyAnimation(self, b"hoverAmount", self)
        self.motion.setDuration(MOTION)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)

    def sizeHint(self):
        width = self.fontMetrics().horizontalAdvance(self.text()) + 28
        if not self.icon().isNull():
            width += 30
        return QSize(max(width, super().sizeHint().width()), CONTROL_HEIGHT)

    def minimumSizeHint(self):
        return self.sizeHint()

    def _set_hover(self, value):
        self._hover = value
        self.update()

    hoverAmount = Property(float, lambda self: self._hover, _set_hover)

    def _animate(self, target):
        self.motion.stop()
        self.motion.setStartValue(self._hover)
        self.motion.setEndValue(target)
        self.motion.start()

    def enterEvent(self, event):
        self._animate(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event):
        c = tokens()
        nav = self.property("navigation")
        base = QColor(
            c["selected"] if self.isChecked() else c["accent"] if self.primary else c["surface"]
        )
        end = QColor(c["selected"] if self.primary else c["hover"])
        amount = self._hover * (0.28 if self.primary else 1)
        fill = QColor.fromRgbF(
            *[base.getRgbF()[i] * (1 - amount) + end.getRgbF()[i] * amount for i in range(4)]
        )
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if nav and not self.isChecked():
            fill.setAlpha(0)
        if not self.isEnabled():
            p.setOpacity(0.42)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isDown():
            rect.adjust(1, 2, -1, 0)
        p.setBrush(fill)
        p.setPen(
            QPen(QColor(c["accent"] if self.hasFocus() else c["line"]), 1)
            if not nav
            else Qt.PenStyle.NoPen
        )
        p.drawRoundedRect(rect, RADIUS, RADIUS)
        if nav and self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c["accent"]), 1))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), RADIUS, RADIUS)
        fg = (
            "#141a25"
            if self.primary and getattr(QApplication.instance(), "atk_theme", "") == "dark"
            else "#ffffff"
            if self.primary
            else c["text"]
        )
        p.setPen(QColor(fg))
        text_rect = rect.adjusted(12, 0, -12, 0)
        if not self.icon().isNull():
            self.icon().paint(p, int(text_rect.left()), int(rect.center().y() - 10), 20, 20)
            text_rect.adjust(30, 0, 0, 0)
        p.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter
            | (Qt.AlignmentFlag.AlignLeft if nav else Qt.AlignmentFlag.AlignHCenter),
            self.text(),
        )


class ComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setView(QListView())
        self.setFixedHeight(CONTROL_HEIGHT)
        self._popup_animation = None

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(tokens()["muted"]), 1.5))
        x, y = self.width() - 20, self.height() // 2
        p.drawLine(x - 4, y - 2, x, y + 2)
        p.drawLine(x, y + 2, x + 4, y - 2)

    def showPopup(self):
        super().showPopup()
        if self._popup_animation:
            self._popup_animation.stop()
            self._popup_animation.deleteLater()
        effect = QGraphicsOpacityEffect(self.view())
        self.view().setGraphicsEffect(effect)
        self._popup_animation = QPropertyAnimation(effect, b"opacity", self)
        self._popup_animation.setDuration(MOTION)
        self._popup_animation.setStartValue(0.0)
        self._popup_animation.setEndValue(1.0)
        self._popup_animation.start()


class Veil(QWidget):
    """Lightweight transition layer: no nested QGraphicsEffects or page copies."""

    def __init__(self, parent):
        super().__init__(parent)
        self._opacity = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def _set_opacity(self, value):
        self._opacity = value
        self.update()

    opacity = Property(float, lambda self: self._opacity, _set_opacity)

    def paintEvent(self, event):
        p = QPainter(self)
        color = QColor(tokens()["bg"])
        color.setAlphaF(self._opacity)
        p.fillRect(self.rect(), color)


class Stack(QStackedWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.veil = Veil(self)
        self.motion = QPropertyAnimation(self.veil, b"opacity", self)
        self.motion.setDuration(MOTION)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.finished.connect(self.veil.hide)
        self.currentChanged.connect(self._fade)

    def _fade(self, _index):
        self.motion.stop()
        self.veil.setGeometry(self.rect())
        self.veil.show()
        self.veil.raise_()
        self.motion.setStartValue(0.8)
        self.motion.setEndValue(0.0)
        self.motion.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.veil.setGeometry(self.rect())


def label(text, role="body"):
    widget = QLabel(text)
    widget.setProperty("role", role)
    widget.setWordWrap(True)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def heading(layout, title, description):
    layout.setContentsMargins(28, 26, 28, 26)
    layout.setSpacing(SPACE)
    layout.addWidget(label(title, "title"))
    layout.addWidget(label(description, "muted"))


def card(parent=None):
    frame = QFrame(parent)
    frame.setObjectName("card")
    effect = QGraphicsDropShadowEffect(frame)
    effect.setBlurRadius(24)
    effect.setOffset(0, 4)
    effect.setColor(QColor(13, 27, 55, 18))
    frame.setGraphicsEffect(effect)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(SPACE)
    return frame, layout


def apply_theme(app, theme):
    app.atk_theme = theme
    c = PALETTES[theme]
    app.setStyle("Fusion")
    palette = QPalette()
    for role, key in (
        (QPalette.ColorRole.Window, "bg"),
        (QPalette.ColorRole.WindowText, "text"),
        (QPalette.ColorRole.Base, "surface"),
        (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.Button, "surface"),
        (QPalette.ColorRole.ButtonText, "text"),
        (QPalette.ColorRole.Highlight, "selected"),
        (QPalette.ColorRole.HighlightedText, "text"),
    ):
        palette.setColor(role, QColor(c[key]))
    app.setPalette(palette)
    app.setFont(
        QFont(
            "Segoe UI"
            if __import__("sys").platform == "win32"
            else ".AppleSystemUIFont"
            if __import__("sys").platform == "darwin"
            else "Inter",
            10,
        )
    )
    app.setStyleSheet(
        """
        QWidget {{ color: {text}; font-size: 13px; }}
        QMainWindow, QDialog {{ background: {bg}; }}
        QWidget#shell {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {bg},stop:1 {soft}); }}
        QFrame#sidebar {{ background: {glass}; border: 1px solid {line}; border-radius: 18px; }}
        QFrame#card, QWidget#activity {{ background: {surface}; border: 1px solid {line}; border-radius: 16px; }}
        QLabel {{ background: transparent; }}
        QLabel[role="title"] {{ font-size: 22px; font-weight: 600; }}
        QLabel[role="hero"] {{ font-size: 26px; font-weight: 600; }}
        QLabel[role="brand"] {{ font-size: 24px; font-weight: 700; }}
        QLabel[role="muted"] {{ color: {muted}; }}
        QLabel[role="eyebrow"] {{ color: {muted}; font-size: 11px; font-weight: 600; }}
        QLabel[role="status"] {{ color: {accent}; background: {hover}; padding: 8px 10px; border-radius: 8px; }}
        QPushButton {{ background: {surface}; border: 1px solid {line}; border-radius: 8px; padding: 4px 12px; min-height: 20px; }}
        QPushButton:hover {{ background: {hover}; }}
        QPushButton:pressed, QPushButton:checked {{ background: {selected}; }}
        QPushButton:focus {{ border-color: {accent}; }}
        QPushButton:disabled {{ color: {muted}; background: {soft}; }}
        QLineEdit, QSpinBox, QComboBox {{ background: {surface}; border: 1px solid {line}; border-radius: 8px; padding: 5px 9px; selection-background-color: {selected}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {accent}; }}
        QSpinBox::up-button, QSpinBox::down-button {{ width: 24px; border: none; background: {hover}; border-radius: 4px; }}
        QComboBox::drop-down {{ border: none; width: 28px; }}
        QAbstractItemView, QPlainTextEdit {{ background: {surface}; border: 1px solid {line}; border-radius: 12px; padding: 8px; selection-background-color: {selected}; selection-color: {text}; outline: 0; }}
        QAbstractItemView::item {{ padding: 8px; border-radius: 8px; }}
        QAbstractItemView::item:hover {{ background: {hover}; }}
        QAbstractItemView::item:selected {{ background: {selected}; color: {text}; }}
        QPlainTextEdit {{ font-family: "Cascadia Code", "SF Mono", "DejaVu Sans Mono"; font-size: 12px; }}
        QCheckBox {{ spacing: 9px; }}
        QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {muted}; border-radius: 5px; background: {surface}; }}
        QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
        QProgressBar {{ background: {line}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
        QProgressBar::chunk {{ background: {accent}; border-radius: 3px; }}
        QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px; }}
        QScrollBar::handle:vertical {{ background: {line}; border-radius: 3px; min-height: 30px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QSplitter::handle {{ background: transparent; height: 8px; }}
        QToolTip {{ color: {text}; background: {surface}; border: 1px solid {line}; padding: 7px; }}
        QScrollArea {{ border: none; background: transparent; }}
        QScrollArea > QWidget > QWidget {{ background: transparent; }}
    """.format(**c)
    )
    for widget in app.allWidgets():
        widget.update()


def animate_dialog(dialog):
    # Animate content rather than native window opacity (unsupported on Wayland).
    dialog._veil = Veil(dialog)
    dialog._appearance = QPropertyAnimation(dialog._veil, b"opacity", dialog)
    dialog._appearance.setDuration(MOTION)
    dialog._appearance.setStartValue(0.8)
    dialog._appearance.setEndValue(0.0)
    dialog._appearance.finished.connect(dialog._veil.hide)

    def begin():
        dialog._veil.setGeometry(dialog.rect())
        dialog._veil.show()
        dialog._veil.raise_()
        dialog._appearance.start()

    QTimer.singleShot(0, begin)


class SpinBox(QSpinBox):
    """Explicit symbols keep step controls legible with every Qt platform style."""

    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionSpinBox()
        self.initStyleOption(option)
        p = QPainter(self)
        p.setPen(QPen(QColor(tokens()["text"]), 1.4))
        for control, plus in (
            (QStyle.SubControl.SC_SpinBoxUp, True),
            (QStyle.SubControl.SC_SpinBoxDown, False),
        ):
            rect = self.style().subControlRect(
                QStyle.ComplexControl.CC_SpinBox, option, control, self
            )
            x, y = rect.center().x(), rect.center().y()
            p.drawLine(x - 3, y, x + 3, y)
            if plus:
                p.drawLine(x, y - 3, x, y + 3)


class CheckBox(QCheckBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            option = QStyleOptionButton()
            self.initStyleOption(option)
            rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(
                QPen(
                    QColor(tokens()["bg"]),
                    2,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            x, y = rect.center().x(), rect.center().y()
            p.drawLine(x - 4, y, x - 1, y + 3)
            p.drawLine(x - 1, y + 3, x + 5, y - 3)


class Toast(QLabel):
    """Transient feedback; the permanent activity log retains the full message."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setProperty("role", "status")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.motion = QPropertyAnimation(self.effect, b"opacity", self)
        self.motion.setDuration(MOTION)
        self.motion.finished.connect(self._finished)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.hide()

    def notify(self, text):
        self.timer.stop()
        self.motion.stop()
        self.setText(text[:240])
        self.setFixedWidth(min(460, self.parentWidget().width() - 48))
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.start()
        self.timer.start(4200)

    def reposition(self):
        self.move(self.parentWidget().width() - self.width() - 24, 42)

    def dismiss(self):
        self.motion.stop()
        self.motion.setStartValue(self.effect.opacity())
        self.motion.setEndValue(0.0)
        self.motion.start()

    def _finished(self):
        if self.effect.opacity() == 0:
            self.hide()
