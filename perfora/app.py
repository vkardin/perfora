import sys


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--worker":
        from .workers import run_worker
        run_worker(sys.argv[2:])
        return

    import ctypes

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Perfora.App")
    except (AttributeError, OSError):
        pass

    from PySide6.QtWidgets import QApplication

    from . import theme
    from .ui.main_window import MainWindow
    from .workers import DATA_DIR, PACKAGE_DIR, ROOT_DIR

    app = QApplication(sys.argv)
    app.setApplicationName("Perfora")
    app.setStyle("Fusion")
    fonts = PACKAGE_DIR / "assets" / "fonts"
    theme.load_fonts(fonts if fonts.is_dir() else ROOT_DIR / "perfora" / "assets" / "fonts")
    app.setStyleSheet(theme.with_images(theme.stylesheet(), DATA_DIR / "ui"))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
