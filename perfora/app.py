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

    app = QApplication(sys.argv)
    app.setApplicationName("Perfora")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.stylesheet())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
