from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import theme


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


# Icons are drawn here on a 24x24 grid, so they look the same on every Windows.
ICONS = {
    "pause": [("fill", (6.5, 5, 4, 14)), ("fill", (13.5, 5, 4, 14))],
    "play": [("solid", ((7.5, 4.5), (19.5, 12), (7.5, 19.5)))],
    "cancel": [("line", ((6, 6), (18, 18))), ("line", ((18, 6), (6, 18)))],
    "folder": [("shape", ((3.5, 19), (3.5, 5.5), (9.5, 5.5), (11.5, 8), (20.5, 8), (20.5, 19)))],
    "delete": [("line", ((4.5, 7), (19.5, 7))), ("line", ((9.5, 7), (9.5, 4), (14.5, 4), (14.5, 7))),
               ("line", ((6.5, 7), (7.5, 20), (16.5, 20), (17.5, 7)))],
    "refresh": [("arc", (4.5, 4.5, 15, 15, 40, 280)), ("line", ((18.8, 3.4), (18, 7.6), (13.8, 7)))],
    "picture": [("shape", ((3.5, 5), (20.5, 5), (20.5, 19), (3.5, 19))),
                ("line", ((4, 17), (9, 11.5), (13, 15.5), (16, 13), (20, 17)))],
    "paste": [("shape", ((5.5, 5.5), (18.5, 5.5), (18.5, 20.5), (5.5, 20.5))), ("fill", (8.5, 3.2, 7, 4.6))],
    "copy": [("shape", ((8.5, 8.5), (19.5, 8.5), (19.5, 20.5), (8.5, 20.5))),
             ("line", ((15.5, 8), (15.5, 3.5), (4.5, 3.5), (4.5, 15.5), (8, 15.5)))],
}


def draw_icon(name, colour, scale=2):
    picture = QPixmap(24 * scale, 24 * scale)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(scale, scale)
    pen = QPen(QColor(colour), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    for kind, data in ICONS[name]:
        painter.setPen(Qt.PenStyle.NoPen if kind in ("fill", "solid") else pen)
        painter.setBrush(QColor(colour) if kind in ("fill", "solid") else Qt.BrushStyle.NoBrush)
        if kind == "fill":
            painter.drawRoundedRect(QRectF(*data), 1, 1)
        elif kind == "arc":
            painter.drawArc(QRectF(*data[:4]), data[4] * 16, data[5] * 16)
        else:
            points = QPolygonF([QPointF(x, y) for x, y in data])
            painter.drawPolyline(points) if kind == "line" else painter.drawPolygon(points)
    painter.end()
    return picture


class IconButton(QPushButton):
    def __init__(self, name, colour, hover):
        super().__init__()
        self.rest, self.over = QIcon(draw_icon(name, colour)), QIcon(draw_icon(name, hover))
        self.setObjectName("Icon")
        self.setIconSize(QSize(18, 18))
        self.setIcon(self.rest)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event):
        self.setIcon(self.over)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setIcon(self.rest)
        super().leaveEvent(event)


def icon_button(name, tip, slot=None, danger=False, colour=theme.SCREEN_DIM):
    hover = theme.SAFELIGHT if danger else (theme.SCREEN if colour == theme.SCREEN_DIM else colour)
    widget = IconButton(name, colour, hover)
    widget.setToolTip(tip)
    widget.setAccessibleName(tip)
    if slot:
        widget.clicked.connect(slot)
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
    """A strip of film from edge to edge: one frame per episode (or 24 for a single file). A frame lights up
    from left to right while its episode arrives; with room to spare the frames carry the episode numbers."""
    TALL, LOW = 76, 40

    def __init__(self, parent=None, inset=theme.MARGIN):
        super().__init__(parent)
        self.inset = inset
        self.frames = []
        self.names = []
        self.paused = False
        self.numbered = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.TALL)

    def set_frames(self, frames, paused=False, numbered=False, tall=True):
        height = self.TALL if tall else self.LOW
        if (frames, paused, numbered, height) == (self.frames, self.paused, self.numbered, self.height()):
            return                       # nothing new: skip the repaint
        self.frames, self.paused, self.numbered = frames, paused, numbered
        self.setFixedHeight(height)
        self.update()

    def set_names(self, names):
        """Words on lit frames instead of progress — the first screen."""
        self.names = names
        self.frames = [(1.0, "active")] * len(names)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        width, height = self.width(), self.height()
        tall = height >= self.TALL
        painter.fillRect(0, 0, width, height, STRIP["film"])
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        # perforation along both edges: the hall shows through
        painter.setBrush(STRIP["hole"])
        hole_w, hole_h, step, edge = (9, 6, 18, 4) if tall else (5, 3, 11, 2)
        for x in range(self.inset % step, width, step):
            painter.drawRoundedRect(QRectF(x, edge, hole_w, hole_h), 1.5, 1.5)
            painter.drawRoundedRect(QRectF(x, height - edge - hole_h, hole_w, hole_h), 1.5, 1.5)
        frames = self.frames or EMPTY_FRAMES
        count = len(frames)
        gap = (5 if tall else 3) if count <= 40 else 1
        top = edge * 2 + hole_h
        frame_height = height - top * 2
        left = self.inset
        frame_width = max(1.5, (width - left * 2 - gap * (count - 1)) / count)
        if count < 24 and not self.names:
            frame_width = min(frame_width, frame_height * 2.2)     # the rest of the strip is a blank leader
        finished = all(fill >= 1.0 for fill, _ in frames) and not self.names
        font = QFont(theme.DISPLAY_FAMILY)
        font.setPixelSize(15 if self.names else (18 if tall else 12))
        painter.setFont(font)
        radius = 2 if frame_width > 8 else 0
        for index, (fill, state) in enumerate(frames):
            rect = QRectF(left + index * (frame_width + gap), top, frame_width, frame_height)
            if state == "error":
                colour = STRIP["error"]
                fill = 1.0
            elif finished:
                colour = STRIP["finished"]
            elif self.paused or state == "stopped":
                colour = STRIP["paused"]
            else:
                colour = STRIP["lit"]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(STRIP["frame"])
            painter.drawRoundedRect(rect, radius, radius)
            lit = QRectF(rect.x(), rect.y(), frame_width * min(1.0, fill), frame_height)
            if fill > 0:
                painter.setBrush(colour)
                painter.drawRoundedRect(lit, radius, radius)
            text = self.names[index] if self.names else (str(index + 1) if self.numbered else "")
            if not text or painter.fontMetrics().horizontalAdvance(text) > frame_width - 4:
                continue
            painter.setPen(STRIP["dark_text"])
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
            if fill > 0:
                painter.save()
                painter.setClipRect(lit)
                painter.setPen(STRIP["ink"])
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
                painter.restore()
        painter.end()


STRIP = {
    "film": QColor(theme.FILM), "hole": QColor(theme.HALL), "frame": QColor(theme.FRAME),
    "error": QColor(theme.SAFELIGHT), "finished": QColor(theme.SCREEN), "paused": QColor("#94743a"),
    "lit": QColor(theme.LAMP), "ink": QColor(theme.LAMP_INK), "dark_text": QColor("#8d7f66"),
}
EMPTY_FRAMES = [(0.0, "empty")] * 24


class NavButton(QPushButton):
    """Sidebar item: a word, with the number of running downloads after it."""

    def __init__(self, text):
        self.name, _, shortcut = text.partition("  ")
        super().__init__(self.name)
        self.setObjectName("Nav")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{self.name} ({shortcut})" if shortcut else self.name)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_badge(self, value):
        self.setText(f"{self.name}  {value}" if value else self.name)


class Row(QFrame):
    """A list row with a hairline under it — lists are rows, not a pile of cards."""

    def __init__(self, parent=None, name="Row"):
        super().__init__(parent)
        self.setObjectName(name)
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
    """First screen of the app: the strip shows where it works, one line says what to do."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 34, 0, 28)
        layout.setSpacing(0)
        strip = FilmStrip()
        strip.setFixedHeight(104)
        strip.set_names(["Rezka", "Кинотеатры", "YouTube", "VK Видео", "Rutube", "SoundCloud"])
        layout.addWidget(strip)
        text = QVBoxLayout()
        text.setContentsMargins(theme.MARGIN, 26, theme.MARGIN, 0)
        text.setSpacing(8)
        text.addWidget(label("Вставь ссылку, и плёнка побежит", "Section"))
        about = label("Сезон, серии и озвучка на выбор, реклама не скачивается. Можно качать несколько сразу. "
                      "Скопированная ссылка подставится сама, когда вернёшься в окно.", "Empty", wrap=True)
        about.setMaximumWidth(620)
        text.addWidget(about)
        text.addWidget(label("Enter скачивает, Esc очищает поле.", "Hint"))
        layout.addLayout(text)
