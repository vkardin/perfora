"""Short helper processes: link checks, search, conversion."""
from PySide6.QtCore import QObject, Signal

from .jobs import LineReader, kill_tree, make_process


class OneShot(QObject):
    line = Signal(str)
    finished = Signal(int)

    def __init__(self, command, profile=None, parent=None):
        super().__init__(parent)
        self.process = make_process(self, command, profile)
        self.reader = LineReader(self.process, self.line.emit)
        self.process.finished.connect(self._done)
        self.process.errorOccurred.connect(self._error)
        self.alive = False

    def start(self):
        self.alive = True
        self.process.start()

    def stop(self):
        if self.alive:
            kill_tree(self.process.processId())

    def _done(self, code, _status):
        self.reader.flush()
        self.alive = False
        self.finished.emit(code)

    def _error(self, error):
        from PySide6.QtCore import QProcess
        if error == QProcess.ProcessError.FailedToStart:
            self.alive = False
            self.line.emit("Не удалось запустить процесс.")
            self.finished.emit(-1)
