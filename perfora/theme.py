"""Perfora design tokens and the Qt stylesheet built from them.

Idea: a projection booth. Warm graphite walls, tungsten light from the projector,
the off-white of a cinema screen. The one bold element is the film-strip progress
(ui/widgets.py: FilmStrip) — everything else stays quiet.
"""

# --- Color ------------------------------------------------------------------
GRAPHITE = "#1b1916"       # window background, booth walls
SURFACE = "#23201c"        # panels, sidebar
RAISED = "#2d2924"         # inputs, list rows on hover
LINE = "#3b362f"           # hairlines, borders
SCREEN = "#efe8da"         # primary text, the projection screen
SCREEN_DIM = "#b4ab99"     # secondary text
SCREEN_FAINT = "#9a917f"   # hints, disabled (4.6:1+ on every surface)
TUNGSTEN = "#f2b04a"       # accent: projector light
TUNGSTEN_HOT = "#ffc46b"   # accent hover
TUNGSTEN_INK = "#211706"   # text on accent
TUNGSTEN_GLOW = "#3b2f1b"  # soft accent fill
SAFELIGHT = "#e2604a"      # errors, cancel
SAGE = "#a6c690"           # done
FILM = "#12100e"           # film base inside the strip

# --- Type -------------------------------------------------------------------
DISPLAY = '"Bahnschrift SemiBold SemiConden", "Bahnschrift SemiBold", "Bahnschrift", "Segoe UI Semibold"'
DISPLAY_FAMILY = "Bahnschrift"
BODY = '"Segoe UI Variable Text", "Segoe UI"'
ICONS = '"Segoe Fluent Icons", "Segoe MDL2 Assets"'
ICON_FAMILIES = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]

SIZE_HINT = 12
SIZE_SMALL = 13
SIZE_BODY = 14
SIZE_SUBHEAD = 16
SIZE_TITLE = 22
SIZE_DISPLAY = 24

# --- Space & shape ------------------------------------------------------------
SPACE = (4, 8, 12, 16, 24, 32)
RADIUS_CONTROL = 6
RADIUS_PANEL = 10

# Segoe Fluent / MDL2 glyphs
GLYPH = {
    "download": "", "search": "", "subscriptions": "", "library": "",
    "convert": "", "settings": "", "log": "", "pause": "", "play": "",
    "cancel": "", "folder": "", "delete": "", "add": "", "refresh": "",
    "check": "", "picture": "", "paste": "", "film": "", "music": "", "history": "", "copy": "",
}


def stylesheet() -> str:
    return f"""
* {{ font-family: {BODY}; font-size: {SIZE_BODY}px; color: {SCREEN}; }}
QMainWindow, QWidget#Root {{ background: {GRAPHITE}; }}
QWidget#Page {{ background: {GRAPHITE}; }}
QToolTip {{ background: {RAISED}; color: {SCREEN}; border: 1px solid {LINE}; padding: 6px 8px; }}

/* sidebar */
QWidget#Sidebar {{ background: {SURFACE}; border-right: 1px solid {LINE}; }}
QLabel#Brand {{ font-family: {DISPLAY}; font-size: 24px; color: {SCREEN}; }}
QLabel#BrandSub {{ color: {SCREEN_FAINT}; font-size: {SIZE_HINT}px; }}
QPushButton#Nav {{ padding: 0; border: none; border-radius: 8px; background: transparent; }}
QPushButton#Nav:hover {{ background: {RAISED}; }}
QPushButton#Nav:checked {{ background: {TUNGSTEN_GLOW}; }}
QLabel#NavGlyph {{ font-family: {ICONS}; font-size: 16px; color: {SCREEN_FAINT}; background: transparent; }}
QLabel#NavText {{ font-size: {SIZE_SMALL + 1}px; color: {SCREEN_DIM}; background: transparent; }}
QLabel#NavGlyph[hover="true"], QLabel#NavText[hover="true"] {{ color: {SCREEN}; }}
QLabel#NavGlyph[active="true"], QLabel#NavText[active="true"] {{ color: {TUNGSTEN}; }}
QLabel#NavText[active="true"] {{ font-weight: 600; }}
QLabel#NavBadge {{
    background: {TUNGSTEN}; color: {TUNGSTEN_INK}; border-radius: 8px; padding: 0 6px;
    font-family: {BODY}; font-size: 11px; font-weight: 700; min-height: 16px; min-width: 6px;
}}
QLabel#BrandName {{ font-family: {DISPLAY}; font-size: 20px; color: {SCREEN}; background: transparent; }}
QLabel#BrandVersion {{ color: {SCREEN_FAINT}; font-size: {SIZE_HINT}px; background: transparent; }}

/* what a link check found */
QFrame#Found {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: {RADIUS_PANEL}px; }}
QLabel#FoundTitle {{ font-family: {DISPLAY}; font-size: 17px; color: {SCREEN}; background: transparent; }}
QLabel#FoundMeta {{ color: {SCREEN_DIM}; font-size: {SIZE_SMALL}px; background: transparent; }}
QLabel#FoundPoster {{ background: {GRAPHITE}; border-radius: 6px; }}

/* page typography */
QLabel#PageTitle {{ font-family: {DISPLAY}; font-size: {SIZE_DISPLAY}px; color: {SCREEN}; }}
QLabel#PageLead {{ color: {SCREEN_DIM}; font-size: {SIZE_BODY}px; }}
QLabel#Section {{ font-family: {DISPLAY}; font-size: {SIZE_SUBHEAD + 2}px; color: {SCREEN}; }}
QLabel#Field {{ color: {SCREEN_DIM}; font-size: {SIZE_SMALL}px; }}
QLabel#Hint {{ color: {SCREEN_FAINT}; font-size: {SIZE_HINT}px; }}
QLabel#MediaTitle {{ font-family: {DISPLAY}; font-size: 16px; color: {SCREEN}; }}
QLabel#MediaMeta {{ color: {SCREEN_DIM}; font-size: {SIZE_SMALL}px; }}
QLabel#Percent {{ font-family: {DISPLAY}; font-size: 18px; color: {SCREEN}; }}
QLabel#Percent[tone="done"] {{ color: {SAGE}; }}
QLabel#Percent[tone="error"] {{ color: {SAFELIGHT}; }}
QLabel#Percent[tone="paused"] {{ color: {SCREEN_FAINT}; }}
QLabel#Chip {{
    background: {RAISED}; color: {SCREEN_DIM}; border: 1px solid {LINE}; border-radius: 11px;
    padding: 3px 10px; font-size: {SIZE_HINT}px;
}}
QLabel#EmptyGlyph {{ font-family: {ICONS}; font-size: 40px; color: {TUNGSTEN}; }}
QLabel#Kbd {{
    background: {SURFACE}; color: {SCREEN_DIM}; border: 1px solid {LINE}; border-bottom-width: 2px;
    border-radius: 4px; padding: 1px 6px; font-size: {SIZE_HINT}px;
}}
QLabel#SourceTag {{
    background: {TUNGSTEN_GLOW}; color: {TUNGSTEN}; border-radius: 4px; padding: 2px 8px;
    font-size: {SIZE_HINT}px; font-weight: 600;
}}
QLabel#Empty {{ color: {SCREEN_FAINT}; font-size: {SIZE_BODY}px; }}
QLabel#Glyph {{ font-family: {ICONS}; color: {SCREEN_FAINT}; }}

/* panels */
QFrame#Panel {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: {RADIUS_PANEL}px; }}
QFrame#Bar {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: {RADIUS_PANEL}px; }}
QFrame#Rule {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Row {{ background: transparent; border: none; border-bottom: 1px solid {LINE}; }}
QFrame#Row:hover {{ background: {SURFACE}; }}

/* inputs */
QLineEdit, QComboBox, QSpinBox {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: {RADIUS_CONTROL}px;
    padding: 7px 10px; selection-background-color: {TUNGSTEN}; selection-color: {TUNGSTEN_INK};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {TUNGSTEN}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {SCREEN_FAINT}; background: {SURFACE}; }}
QLineEdit#Omnibox {{ font-size: 15px; padding: 9px 12px; background: {GRAPHITE}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: none; width: 0; }}
QComboBox QAbstractItemView {{
    background: {RAISED}; border: 1px solid {LINE}; selection-background-color: {TUNGSTEN_GLOW};
    selection-color: {TUNGSTEN}; outline: none; padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

/* buttons */
QPushButton {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: {RADIUS_CONTROL}px;
    padding: 8px 16px; color: {SCREEN};
}}
QPushButton:hover {{ border-color: {SCREEN_FAINT}; }}
QPushButton:pressed {{ background: {LINE}; }}
QPushButton:disabled {{ color: {SCREEN_FAINT}; border-color: {RAISED}; }}
QPushButton:focus {{ outline: none; border-color: {TUNGSTEN}; }}
QPushButton#Primary {{
    background: {TUNGSTEN}; border: 1px solid {TUNGSTEN}; color: {TUNGSTEN_INK}; font-weight: 700;
    padding: 9px 22px;
}}
QPushButton#Primary:hover {{ background: {TUNGSTEN_HOT}; border-color: {TUNGSTEN_HOT}; }}
QPushButton#Primary:disabled {{ background: {RAISED}; border-color: {RAISED}; color: {SCREEN_FAINT}; }}
QPushButton#Quiet {{ background: transparent; border: 1px solid transparent; color: {SCREEN_DIM}; padding: 6px 10px; }}
QPushButton#Quiet:hover {{ color: {SCREEN}; background: {RAISED}; }}
QPushButton#Danger {{ background: transparent; border: 1px solid transparent; color: {SAFELIGHT}; padding: 6px 10px; }}
QPushButton#Danger:hover {{ background: #3a1f19; }}
QPushButton#Icon {{
    font-family: {ICONS}; font-size: 14px; background: transparent; border: 1px solid transparent;
    color: {SCREEN_DIM}; padding: 6px; min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
}}
QPushButton#Icon:hover {{ background: {RAISED}; color: {SCREEN}; }}
QPushButton#IconDanger {{
    font-family: {ICONS}; font-size: 13px; background: transparent; border: 1px solid transparent;
    color: {SCREEN_DIM}; padding: 6px; min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
}}
QPushButton#IconDanger:hover {{ background: #3a1f19; color: {SAFELIGHT}; }}

/* segmented choice (radio-like buttons) */
QPushButton#Segment {{
    background: transparent; border: 1px solid {LINE}; border-radius: 0; padding: 7px 14px; color: {SCREEN_DIM};
}}
QPushButton#Segment:checked {{ background: {SCREEN}; color: {GRAPHITE}; border-color: {SCREEN}; }}
QPushButton#Segment[first="true"] {{ border-top-left-radius: {RADIUS_CONTROL}px; border-bottom-left-radius: {RADIUS_CONTROL}px; }}
QPushButton#Segment[last="true"] {{ border-top-right-radius: {RADIUS_CONTROL}px; border-bottom-right-radius: {RADIUS_CONTROL}px; }}

QCheckBox {{ spacing: 8px; color: {SCREEN}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {SCREEN_FAINT}; border-radius: 4px; background: {RAISED}; }}
QCheckBox::indicator:checked {{ background: {TUNGSTEN}; border-color: {TUNGSTEN}; }}

/* lists, log, scroll */
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QListWidget {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: {RADIUS_PANEL}px; padding: 4px; outline: none; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {TUNGSTEN_GLOW}; color: {SCREEN}; }}
QListWidget::item:hover {{ background: {RAISED}; }}
QListWidget#Posters {{ background: transparent; border: none; padding: 0; }}
QListWidget#Posters::item {{ padding: 6px; border-radius: 10px; color: {SCREEN}; font-size: {SIZE_SMALL}px; }}
QListWidget#Posters::item:hover {{ background: {SURFACE}; }}
QListWidget#Posters::item:selected {{ background: {RAISED}; color: {SCREEN}; }}
QMenu {{ background: {RAISED}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {TUNGSTEN_GLOW}; color: {TUNGSTEN}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QPlainTextEdit#Log {{
    background: {FILM}; border: 1px solid {LINE}; border-radius: {RADIUS_PANEL}px; padding: 10px;
    font-family: "Cascadia Mono", Consolas; font-size: 12px; color: {SCREEN_DIM};
}}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {SCREEN_FAINT}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QScrollBar:horizontal {{ height: 0; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; max-height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {TUNGSTEN}; border-radius: 3px; }}

QStatusBar {{ background: {SURFACE}; border-top: 1px solid {LINE}; color: {SCREEN_DIM}; min-height: 26px; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {SCREEN_DIM}; font-size: {SIZE_HINT}px; }}
QMessageBox {{ background: {SURFACE}; }}
"""
