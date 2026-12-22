"""Perfora design tokens and the Qt stylesheet built from them.

Two colours: the dark of the hall and the light of the projector lamp. The one bold element is the film
itself (ui/widgets.py: FilmStrip): every download is a strip running from edge to edge, a frame per episode,
and a frame lights up as its episode arrives.
"""
import re

# --- Colour -----------------------------------------------------------------
HALL = "#17130d"           # window background
SURFACE = "#211b13"        # hover, menus
RAISED = "#2c2419"         # inputs, plain buttons
LINE = "#3a3022"           # hairlines
SCREEN = "#fbf3e2"         # text, a finished strip
SCREEN_DIM = "#c4b79f"     # secondary text
SCREEN_FAINT = "#a09378"   # hints
LAMP = "#ffb52e"           # the lamp: the link band, lit frames
LAMP_HOT = "#ffc657"
LAMP_INK = "#1d1403"       # text on the lamp
LAMP_SOFT = "#f7a409"      # controls on the lamp band
LAMP_INK_DIM = "#4a3405"
SAFELIGHT = "#ff6a4d"      # errors, cancel
FILM = "#33291b"           # film base
FRAME = "#1d170f"          # a frame nothing was exposed on yet

# The bundled fonts carry two weights each. Geologica: 400 is its SemiBold; Onest: 700 is its SemiBold.
# --- Type -------------------------------------------------------------------
DISPLAY_FAMILY = "Geologica"
DISPLAY = '"Geologica", "Segoe UI Semibold"'
BODY = '"Onest", "Segoe UI"'

SIZE_HINT = 13
SIZE_SMALL = 13
SIZE_BODY = 14
SIZE_SUBHEAD = 18
SIZE_TITLE = 30

MARGIN = 28
RADIUS_CONTROL = 8


def load_fonts(folder):
    from PySide6.QtGui import QFontDatabase
    for path in sorted(folder.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def stylesheet() -> str:
    return f"""
* {{ font-family: {BODY}; font-size: {SIZE_BODY}px; color: {SCREEN}; }}
QMainWindow, QWidget#Root, QWidget#Page {{ background: {HALL}; }}
QToolTip {{ background: {RAISED}; color: {SCREEN}; border: 1px solid {LINE}; padding: 6px 8px; }}

/* sidebar */
QWidget#Sidebar {{ background: {HALL}; border-right: 1px solid {LINE}; }}
QLabel#BrandName {{ font-family: {DISPLAY}; font-size: 22px; font-weight: 700; color: {SCREEN}; }}
QPushButton#Nav {{
    padding: 7px 0 7px 24px; border: none; border-radius: 0; background: transparent; text-align: left;
    font-size: 15px; color: {SCREEN_DIM};
}}
QPushButton#Nav:hover {{ color: {SCREEN}; background: {SURFACE}; }}
QPushButton#Nav:checked {{ color: {LAMP}; font-weight: 700; }}
QPushButton#Nav:focus {{ border: none; background: {SURFACE}; }}

/* type */
QLabel#PageTitle {{ font-family: {DISPLAY}; font-size: {SIZE_TITLE}px; font-weight: 700; color: {SCREEN}; }}
QLabel#Section {{ font-family: {DISPLAY}; font-size: {SIZE_SUBHEAD}px; font-weight: 700; color: {SCREEN}; }}
QLabel#Field {{ color: {SCREEN_DIM}; }}
QLabel#Hint {{ color: {SCREEN_FAINT}; font-size: {SIZE_HINT}px; }}
QLabel#MediaTitle {{ font-family: {DISPLAY}; font-size: 16px; font-weight: 400; color: {SCREEN}; }}
QLabel#MediaMeta {{ color: {SCREEN_DIM}; font-size: {SIZE_SMALL}px; }}
QLabel#JobTitle {{ font-family: {DISPLAY}; font-size: 20px; font-weight: 400; color: {SCREEN}; }}
QLabel#Percent {{ font-family: {DISPLAY}; font-size: 30px; font-weight: 700; color: {LAMP}; }}
QLabel#Percent[tone="done"] {{ font-size: 16px; font-weight: 700; color: {SCREEN}; }}
QLabel#Percent[tone="error"] {{ color: {SAFELIGHT}; }}
QLabel#Percent[tone="paused"] {{ color: {SCREEN_FAINT}; }}
QLabel#Empty {{ color: {SCREEN_DIM}; font-size: 15px; }}

/* the lamp band with the link */
QFrame#Lamp {{ background: {LAMP}; border: none; }}
QFrame#Lamp QLabel {{ color: {LAMP_INK}; background: transparent; }}
QFrame#Lamp QLabel#PageTitle {{ color: {LAMP_INK}; }}
QFrame#Lamp QLabel#FoundTitle {{ font-family: {DISPLAY}; font-size: 20px; font-weight: 400; }}
QFrame#Lamp QLabel#Hint[error="true"] {{ font-weight: 700; }}
QFrame#Lamp QLineEdit, QFrame#Lamp QComboBox, QFrame#Lamp QSpinBox {{
    background: {LAMP_SOFT}; border: 1px solid {LAMP_INK_DIM}; color: {LAMP_INK};
    selection-background-color: {LAMP_INK}; selection-color: {LAMP};
}}
QFrame#Lamp QLineEdit:focus, QFrame#Lamp QComboBox:focus, QFrame#Lamp QSpinBox:focus {{ border: 2px solid {LAMP_INK}; }}
QFrame#Lamp QComboBox QLineEdit, QFrame#Lamp QComboBox QLineEdit:focus {{ border: none; background: transparent; padding: 0; }}
QFrame#Lamp QLineEdit#Omnibox {{ font-size: 17px; padding: 11px 14px; background: {SCREEN}; border: 2px solid {LAMP_INK}; }}
QFrame#Lamp QPushButton {{ background: transparent; border: 2px solid {LAMP_INK}; color: {LAMP_INK}; font-weight: 700; }}
QFrame#Lamp QPushButton:hover {{ background: {LAMP_HOT}; }}
QFrame#Lamp QPushButton:disabled {{ color: {LAMP_INK_DIM}; border-color: {LAMP_INK_DIM}; }}
QFrame#Lamp QPushButton#Primary {{ background: {LAMP_INK}; border-color: {LAMP_INK}; color: {LAMP}; }}
QFrame#Lamp QPushButton#Primary:hover {{ background: #352606; }}
QFrame#Lamp QPushButton#Icon {{ border: none; }}
QFrame#Lamp QPushButton#Quiet {{ border: 2px solid transparent; text-decoration: underline; }}
QFrame#Lamp QCheckBox {{ color: {LAMP_INK}; }}
QFrame#Lamp QCheckBox::indicator {{ background: {LAMP_SOFT}; border: 2px solid {LAMP_INK}; }}
QFrame#Lamp QCheckBox::indicator:checked {{ background: {LAMP_INK}; image: url("%CHECK_LAMP%"); }}

/* lists are rows */
QFrame#Rule {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Row {{ background: transparent; border: none; border-bottom: 1px solid {LINE}; }}
QFrame#Row:hover {{ background: {SURFACE}; }}
QFrame#Job {{ background: transparent; border: none; }}

/* inputs */
QLineEdit, QComboBox, QSpinBox {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: {RADIUS_CONTROL}px;
    padding: 8px 11px; selection-background-color: {LAMP}; selection-color: {LAMP_INK};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {LAMP}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {SCREEN_FAINT}; background: {SURFACE}; }}
QLineEdit#Omnibox {{ font-size: 16px; padding: 10px 14px; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url("%DOWN%"); width: 12px; height: 12px; }}
QFrame#Lamp QComboBox::down-arrow {{ image: url("%DOWN_LAMP%"); }}
QComboBox QAbstractItemView {{
    background: {RAISED}; color: {SCREEN}; border: 1px solid {LINE}; selection-background-color: {LAMP};
    selection-color: {LAMP_INK}; outline: none; padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

/* buttons */
QPushButton {{
    background: {RAISED}; border: 1px solid {RAISED}; border-radius: {RADIUS_CONTROL}px;
    padding: 8px 16px; color: {SCREEN};
}}
QPushButton:hover {{ background: {LINE}; }}
QPushButton:disabled {{ color: {SCREEN_FAINT}; }}
QPushButton:focus {{ outline: none; border-color: {LAMP}; }}
QPushButton#Primary {{ background: {LAMP}; border-color: {LAMP}; color: {LAMP_INK}; font-weight: 700; padding: 8px 20px; }}
QPushButton#Primary:hover {{ background: {LAMP_HOT}; border-color: {LAMP_HOT}; }}
QPushButton#Primary:disabled {{ background: {RAISED}; border-color: {RAISED}; color: {SCREEN_FAINT}; }}
QPushButton#Quiet {{ background: transparent; border: 1px solid transparent; color: {SCREEN_DIM}; padding: 7px 10px; }}
QPushButton#Quiet:hover {{ color: {SCREEN}; background: {RAISED}; }}
QPushButton#Icon {{
    background: transparent; border: 1px solid transparent; padding: 0;
    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
}}
QPushButton#Icon:hover {{ background: {RAISED}; }}
QPushButton#Icon:focus {{ border-color: {LAMP}; }}

/* one of several */
QPushButton#Segment {{
    background: transparent; border: 1px solid {LINE}; border-left: none; border-radius: 0; padding: 8px 15px;
    color: {SCREEN_DIM};
}}
QPushButton#Segment:hover {{ color: {SCREEN}; background: {SURFACE}; }}
QPushButton#Segment:checked {{ background: {LAMP}; color: {LAMP_INK}; border-color: {LAMP}; font-weight: 700; }}
QPushButton#Segment[first="true"] {{ border-left: 1px solid {LINE}; border-top-left-radius: {RADIUS_CONTROL}px; border-bottom-left-radius: {RADIUS_CONTROL}px; }}
QPushButton#Segment[last="true"] {{ border-top-right-radius: {RADIUS_CONTROL}px; border-bottom-right-radius: {RADIUS_CONTROL}px; }}

QCheckBox {{ spacing: 9px; color: {SCREEN}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 2px solid {SCREEN_FAINT}; border-radius: 4px; background: transparent; }}
QCheckBox::indicator:checked {{ background: {LAMP}; border-color: {LAMP}; image: url("%CHECK%"); }}

/* lists, log, scroll */
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QListWidget {{ background: transparent; border: none; padding: 0; outline: none; }}
QListWidget::item {{ padding: 9px 4px; border-bottom: 1px solid {LINE}; }}
QListWidget::item:hover {{ background: {SURFACE}; }}
QListWidget::item:selected {{ background: {RAISED}; color: {SCREEN}; }}
QListWidget#Posters::item {{ padding: 6px; border: none; border-radius: {RADIUS_CONTROL}px; color: {SCREEN}; font-size: {SIZE_SMALL}px; }}
QMenu {{ background: {RAISED}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {LAMP}; color: {LAMP_INK}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QPlainTextEdit#Log {{
    background: transparent; border: none; border-top: 1px solid {LINE}; padding: 10px 0;
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; color: {SCREEN_DIM};
}}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {SCREEN_FAINT}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QScrollBar:horizontal {{ height: 0; }}

QStatusBar {{ background: {HALL}; border-top: 1px solid {LINE}; min-height: 28px; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {SCREEN_DIM}; font-size: {SIZE_HINT}px; }}
QMessageBox {{ background: {SURFACE}; }}
"""


def with_images(sheet, folder):
    """Qt takes the tick and the arrow only as files: draw them once into the data folder."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF
    shapes = {"CHECK": (LAMP_INK, ((5, 12.5), (10, 17), (19, 7))), "CHECK_LAMP": (LAMP, ((5, 12.5), (10, 17), (19, 7))),
              "DOWN": (SCREEN_DIM, ((5, 9), (12, 16), (19, 9))), "DOWN_LAMP": (LAMP_INK, ((5, 9), (12, 16), (19, 9)))}
    folder.mkdir(parents=True, exist_ok=True)

    def path(match):
        colour, points = shapes[match[1]]
        target = folder / f"{match[1].lower()}.png"
        picture = QPixmap(48, 48)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(2, 2)
        painter.setPen(QPen(QColor(colour), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
        painter.end()
        picture.save(str(target))
        return target.as_posix()
    return re.sub(r"%([A-Z_]+)%", path, sheet)
