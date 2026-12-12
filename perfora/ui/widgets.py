from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import theme
from ..theme import GLYPH


def label(text="", name=None, wrap=False, parent=None):
    widget = QLabel(text, parent)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return widget


def button(text, slot=None, name=None, tip=None):
    widget = QPushButton(text)
    if name:
        widget.setObjectName(name)
    if slot:
        widget.clicked.connect(slot)
    if tip:
        widget.setToolTip(tip)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def icon_button(glyph, tip, slot=None, danger=False):
    widget = button(GLYPH[glyph], slot, "IconDanger" if danger else "Icon", tip)
    widget.setAccessibleName(tip)
    return widget


def rule():
    line = QFrame()
    line.setObjectName("Rule")
    return line


def page_header(title, lead=None):
    """Pages carry only a title — explanations live in empty states and hints, not above the content."""
    box = QVBoxLayout()
    box.setSpacing(0)
    box.addWidget(label(title, "PageTitle"))
    return box


class Segmented(QWidget):
    """A row of mutually exclusive choices."""
    changed = Signal(object)

    def __init__(self, choices, current=None, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.group = QButtonGroup(self)
        self.values = []
        for index, (value, text) in enumerate(choices):
            item = button(text, name="Segment")
            item.setCheckable(True)
            item.setProperty("first", index == 0)
            item.setProperty("last", index == len(choices) - 1)
            self.group.addButton(item, index)
            self.values.append(value)
            layout.addWidget(item)
            if value == current:
                item.setChecked(True)
        if self.group.checkedId() < 0 and self.values:
            self.group.button(0).setChecked(True)
        self.group.idClicked.connect(lambda index: self.changed.emit(self.values[index]))
        layout.addStretch(1)

    def value(self):
        index = self.group.checkedId()
        return self.values[index] if index >= 0 else None

    def set_value(self, value):
        if value in self.values:
            self.group.button(self.values.index(value)).setChecked(True)


class FilmStrip(QWidget):
    """Progress as a strip of film: one frame per episode (or 24 frames for a single file)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.frames = []
        self.paused = False
        self.setMinimumHeight(30)
        self.setMaximumHeight(30)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_frames(self, frames, paused=False):
        if frames == self.frames and paused == self.paused:
            return                       # nothing new: skip the repaint
        self.frames = frames
        self.paused = paused
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        width, height = self.width(), self.height()
        base = QPainterPath()
        base.addRoundedRect(QRectF(0, 0, width, height), 4, 4)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillPath(base, STRIP_COLORS["film"])
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)   # the rest is plain rectangles
        # sprocket holes along both edges
        hole = STRIP_COLORS["hole"]
        for x in range(6, width - 4, 11):
            painter.fillRect(x, 3, 5, 3, hole)
            painter.fillRect(x, height - 6, 5, 3, hole)
        frames = self.frames or EMPTY_FRAMES
        count = len(frames)
        gap = 3 if count <= 40 else 1
        left, top, bottom = 6, 9, height - 9
        usable = width - 12 - gap * (count - 1)
        frame_width = max(2.0, usable / count)
        complete = all(fill >= 1.0 for fill, _ in frames)
        for index, (fill, state) in enumerate(frames):
            x = left + index * (frame_width + gap)
            rect = QRectF(x, top, frame_width, bottom - top)
            painter.fillRect(rect, STRIP_COLORS["frame"])
            if state == "error":
                painter.fillRect(rect, STRIP_COLORS["error"])
                continue
            if fill <= 0:
                continue
            if complete:
                color = STRIP_COLORS["complete"]
            elif self.paused or state == "stopped":
                color = STRIP_COLORS["stopped"]
            else:
                color = STRIP_COLORS["active"]
            painter.fillRect(QRectF(x, top, frame_width * min(1.0, fill), bottom - top), color)
        painter.end()


STRIP_COLORS = {
    "film": QColor(theme.FILM), "hole": QColor("#3a342c"), "frame": QColor("#2a2520"),
    "error": QColor(theme.SAFELIGHT), "complete": QColor(theme.SAGE), "stopped": QColor("#9a7a45"),
    "active": QColor(theme.TUNGSTEN),
}
EMPTY_FRAMES = [(0.0, "empty")] * 24


class NavButton(QPushButton):
    """Sidebar item: icon and name side by side, the shortcut in the tooltip."""

    def __init__(self, glyph, text):
        super().__init__()
        name, _, shortcut = text.partition("  ")
        self.setObjectName("Nav")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{name} ({shortcut})" if shortcut else name)
        self.setAccessibleName(name)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 10, 0)
        row.setSpacing(12)
        self.glyph = label(GLYPH[glyph], "NavGlyph")
        self.glyph.setFixedWidth(18)
        self.glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text = label(name, "NavText")
        self.badge = label("", "NavBadge")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.hide()
        for widget in (self.glyph, self.text, self.badge):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(self.glyph)
        row.addWidget(self.text, 1)
        row.addWidget(self.badge)
        self.toggled.connect(self._restyle)
        self._restyle(False)

    def _restyle(self, active):
        for widget in (self.glyph, self.text):
            widget.setProperty("active", bool(active))
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def enterEvent(self, event):
        for widget in (self.glyph, self.text):
            widget.setProperty("hover", True)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        super().enterEvent(event)

    def leaveEvent(self, event):
        for widget in (self.glyph, self.text):
            widget.setProperty("hover", False)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        super().leaveEvent(event)

    def set_badge(self, value):
        self.badge.setText(str(value))
        self.badge.setVisible(bool(value))


class Row(QFrame):
    """A list row with a hairline under it — lists are rows, not a pile of cards."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.on_double_click = None

    def mouseDoubleClickEvent(self, event):
        if self.on_double_click:
            self.on_double_click()
        super().mouseDoubleClickEvent(event)


class EmptyState(QWidget):
    def __init__(self, title, text, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 28, 0, 28)
        layout.setSpacing(6)
        layout.addWidget(label(title, "Section"))
        layout.addWidget(label(text, "Empty", wrap=True))


class EmptyDownloads(QWidget):
    """First screen of the app: what to do and where it works, without a wall of text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 36, 0, 28)
        layout.setSpacing(10)
        glyph = label(GLYPH["film"], "EmptyGlyph")
        layout.addWidget(glyph)
        layout.addWidget(label("Вставь ссылку — остальное Perfora сделает сама", "Section"))
        layout.addWidget(label("Фильмы и сериалы с любого онлайн-кинотеатра: сезон, серии и озвучка на выбор, "
                               "без рекламы. А ещё видео и плейлисты. Можно качать несколько сразу, скопированная "
                               "ссылка подставится сама, когда вернёшься в окно.", "Empty", wrap=True))
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for name in ("Rezka", "онлайн-кинотеатры", "YouTube", "VK Видео", "Rutube", "Twitch", "SoundCloud"):
            chips.addWidget(label(name, "Chip"))
        chips.addStretch(1)
        layout.addLayout(chips)
        keys = QHBoxLayout()
        keys.setSpacing(6)
        for key, text in (("Enter", "скачать"), ("Ctrl+V", "вставить"), ("Esc", "очистить")):
            keys.addWidget(label(key, "Kbd"))
            keys.addWidget(label(text, "Hint"))
            keys.addSpacing(10)
        keys.addStretch(1)
        layout.addLayout(keys)
