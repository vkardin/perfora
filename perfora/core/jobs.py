"""Download jobs: several run at once, the rest wait in the queue."""
import re
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from ..workers import worker_environment

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Progress lines arrive many times a second from every worker; compile the patterns once.
LINE_SPLIT = re.compile(rb"\r?\n|\r")
RE_STATS = re.compile(r"@@stats (\S+) (\d+) (\d+) (-?\d+)\s*")
RE_FILE_ERROR = re.compile(r"@@file-error (\S+)\s*")
RE_FILE = re.compile(r"@@file (\S+) (\d+)\s*")
RE_PROGRESS = re.compile(r"@@progress (\d+) (\d+)\s*")
RE_YTDLP = re.compile(r"^\[download\]\s+(\d+(?:\.\d+)?)%(?:.*?\bat\s+(\S+)\s+ETA\s+(\S+))?")
RE_ITEM = re.compile(r"Downloading (?:item|video) (\d+) of (\d+)")
RE_DEST = re.compile(r"^\[(?:download|ExtractAudio|Merger)\] Destination: (.+)$")
RE_TITLE = re.compile(r"(.+?) — (сезон \d+|фильм)\s*")
RE_SPEED = re.compile(r"([\d.]+)\s*([KMG]?i?B)/s", re.IGNORECASE)
UNITS = {"b": 1, "kib": 1024, "kb": 1000, "mib": 1048576, "mb": 1e6, "gib": 1073741824, "gb": 1e9}

# The UI is repainted at most this often, however chatty the workers are.
UI_INTERVAL_MS = 200


def kill_tree(pid):
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=CREATE_NO_WINDOW)
    except OSError:
        pass


def make_process(parent, command, profile=None):
    process = QProcess(parent)
    environment = QProcessEnvironment()
    for key, value in worker_environment(profile).items():
        environment.insert(key, value)
    process.setProcessEnvironment(environment)
    process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
    process.setProgram(command[0])
    process.setArguments(command[1:])
    return process


class LineReader:
    """Collects QProcess output and hands out complete lines."""

    def __init__(self, process, callback):
        self.buffer = b""
        self.process = process
        self.callback = callback
        process.readyReadStandardOutput.connect(self.read)

    def read(self):
        self.buffer += bytes(self.process.readAllStandardOutput())
        if not self.buffer:
            return
        *lines, self.buffer = LINE_SPLIT.split(self.buffer)
        for line in lines:
            if line.strip():
                self.callback(line.decode("utf-8", "replace"))

    def flush(self):
        self.read()
        if self.buffer.strip():
            self.callback(self.buffer.decode("utf-8", "replace"))
        self.buffer = b""


class Job:
    counter = 0

    def __init__(self, label, command, source="", uses_browser=False, headless=False, kind="video",
                 url="", folder=""):
        Job.counter += 1
        self.id = Job.counter
        self.label = label
        self.title = label
        self.command = list(command)
        self.source = source
        self.uses_browser = uses_browser
        self.headless = headless
        self.kind = kind
        self.url = url
        self.folder = folder
        self.state = "queued"          # queued running stopping paused done error browser
        self.cancel = False
        self.process = None
        self.reader = None
        self.profile = None
        self.done = 0
        self.total = 0
        self.percent = 0.0
        self.files = {}                 # name -> dict(percent, detail, state, speed)
        self.note = ""
        self.meta = {}                  # season, voice, quality, audio_only — for the history
        self.auto = False               # started by a subscription check, not by hand
        self.paths = []                 # folders and files the worker reported
        self.got_files = False          # at least one file finished in this run

    @property
    def speed(self):
        """Current download speed of the job in bytes per second."""
        return sum(info.get("speed", 0) for info in self.files.values() if info["state"] == "active")

    @property
    def active(self):
        return self.state in ("running", "stopping")

    def key(self):
        return tuple(self.command)

    def to_dict(self):
        return dict(label=self.label, title=self.title, command=self.command, source=self.source,
                    uses_browser=self.uses_browser, headless=self.headless, kind=self.kind, url=self.url,
                    folder=self.folder, meta=self.meta, auto=self.auto)

    @classmethod
    def from_dict(cls, data):
        job = cls(data["label"], data["command"], data.get("source", ""), data.get("uses_browser", False),
                  data.get("headless", False), data.get("kind", "video"), data.get("url", ""),
                  data.get("folder", ""))
        job.title = data.get("title") or job.label
        job.meta = dict(data.get("meta") or {})
        job.auto = bool(data.get("auto", False))
        return job

    def frames(self):
        """State of every film frame for the strip: list of (fill 0..1, state)."""
        if self.total > 1:
            frames = []
            for index in range(self.total):
                if index < self.done:
                    frames.append((1.0, "done"))
                else:
                    frames.append((0.0, "empty"))
            active = [f for f in self.files.values() if f["state"] in ("active", "error")]
            slot = self.done
            for info in active:
                if slot < self.total:
                    frames[slot] = (info["percent"] / 100, info["state"])
                    slot += 1
            return frames
        count = 24
        filled = self.percent / 100 * count
        state = "error" if self.state == "error" else ("done" if self.state == "done" else "active")
        return [(max(0.0, min(1.0, filled - index)), state) for index in range(count)]


class JobManager(QObject):
    changed = Signal(object)           # one job updated
    listChanged = Signal()             # jobs added/removed/state changed
    log = Signal(str)
    status = Signal(str)
    jobFinished = Signal(object)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.jobs = []
        self.pending = []
        self.queue_paused = False
        self.closing = False
        self.reserved_profiles = set()
        self.history = None             # core.history.History, set by the main window
        # Output lines only mark jobs as dirty; a timer tells the UI a few times per second.
        self._dirty = {}
        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.setInterval(UI_INTERVAL_MS)
        self._flush_timer.timeout.connect(self._flush_changes)

    def _mark(self, job):
        self._dirty[job.id] = job
        if not self._flush_timer.isActive():
            self._flush_timer.start()

    def _flush_changes(self):
        dirty, self._dirty = self._dirty, {}
        for job in dirty.values():
            self.changed.emit(job)

    def total_speed(self):
        return sum(job.speed for job in self.running())

    # -------------------------------------------------------------- queries
    def running(self):
        return [job for job in self.jobs if job.active]

    def free_slots(self):
        return int(self.settings.get("max_jobs", 3)) - len(self.running())

    def known(self, job):
        keys = {item.key() for item in self.pending} | {item.key() for item in self.jobs if item.active}
        return job.key() in keys

    def free_profile(self):
        used = {job.profile for job in self.jobs if job.active and job.uses_browser} | self.reserved_profiles
        if None not in used:
            return None
        number = 1
        while f"slot{number}" in used:
            number += 1
        return f"slot{number}"

    # -------------------------------------------------------------- actions
    def add(self, job, start_now=True):
        if self.known(job):
            self.status.emit("Эта загрузка уже идёт или ждёт в очереди")
            return False
        if not start_now or self.free_slots() <= 0:
            job.state = "queued"
            self.pending.append(job)
            if start_now:
                self.queue_paused = False
                self.status.emit("Все слоты заняты: начнётся, как только один освободится")
            else:
                self.status.emit(f"Добавлено в очередь: {job.title}")
            self.listChanged.emit()
            return True
        self.launch(job)
        return True

    def launch(self, job):
        job.profile = self.free_profile() if job.uses_browser else None
        command = job.command + (["--headless"] if job.headless else [])
        job.process = make_process(self, command, job.profile)
        job.reader = LineReader(job.process, lambda line, job=job: self.on_line(job, line))
        job.process.finished.connect(lambda code, _status, job=job: self.on_finished(job, code))
        job.process.errorOccurred.connect(lambda error, job=job: self.on_error(job, error))
        job.state = "running"
        job.cancel = False
        job.files.clear()
        job.note = ""
        job.got_files = False
        if self.history is not None:
            self.history.started(job)
        if job not in self.jobs:
            self.jobs.append(job)
        self.prune()
        job.process.start()
        self.log.emit(f"\n▶ {job.title}\n")
        self.status.emit(f"Качаю: {job.title}")
        self.listChanged.emit()

    def prune(self):
        finished = [job for job in self.jobs if job.state == "done"]
        while len(self.jobs) > 6 and finished:
            self.jobs.remove(finished.pop(0))

    def stop(self, job, cancel=False):
        if not job.active or job.process is None:
            return
        job.cancel = cancel
        job.state = "stopping"
        self.changed.emit(job)
        kill_tree(job.process.processId())

    def pause(self, job):
        self.stop(job)

    def cancel(self, job):
        if job.active:
            self.stop(job, cancel=True)
        elif job in self.jobs:
            self.jobs.remove(job)
            self.listChanged.emit()

    def pause_all(self):
        self.queue_paused = True
        for job in self.running():
            self.stop(job)
        self.listChanged.emit()

    def resume(self, job):
        if job.active:
            return
        if job in self.jobs:
            self.jobs.remove(job)
        job.state = "queued"
        if self.free_slots() > 0:
            self.launch(job)
        else:
            self.pending.insert(0, job)
            self.status.emit("Слоты заняты: продолжу, как только один освободится")
            self.listChanged.emit()

    def dismiss_finished(self):
        before = len(self.jobs)
        self.jobs = [job for job in self.jobs if job.active or job.state in ("paused", "error", "browser")]
        if len(self.jobs) != before:
            self.listChanged.emit()

    def dismiss(self, job):
        if not job.active and job in self.jobs:
            self.jobs.remove(job)
            self.listChanged.emit()

    def remove_pending(self, index):
        if 0 <= index < len(self.pending):
            self.pending.pop(index)
            self.listChanged.emit()

    def start_queue(self):
        self.queue_paused = False
        self.fill()

    def fill(self):
        while self.pending and self.free_slots() > 0 and not self.queue_paused and not self.closing:
            job = self.pending.pop(0)
            self.log.emit(f"\nИз очереди: {job.title}\n")
            self.launch(job)
        self.listChanged.emit()

    # -------------------------------------------------------------- output
    def on_line(self, job, value):
        if self.parse(job, value):
            if job.state == "running":
                job.percent = self.overall(job)
            self._mark(job)
            return
        prefix = f"[{job.title[:28]}] " if len(self.running()) > 1 else ""
        self.log.emit(prefix + value + "\n")
        if "Executable doesn't exist" in value or "playwright install" in value:
            self.log.emit("Нужен Chromium: открой «Настройки» и нажми «Установить Chromium».\n")
            job.note = "нужен Chromium"
        self._mark(job)

    def parse(self, job, value):
        if value.startswith("Папка: "):
            self._remember_path(job, value[len("Папка: "):].strip())
            return False
        if not value.startswith(("@@", "[")) and "—" not in value and "Downloading" not in value:
            return False          # an ordinary log line: skip the pattern matching
        match = RE_STATS.fullmatch(value)
        if match:
            name, percent, speed, eta = match.groups()
            eta = int(eta)
            left = "считаю…" if eta < 0 else f"ещё {eta // 60}:{eta % 60:02d}"
            job.files[name] = dict(percent=int(percent), detail=f"{int(speed) / 1048576:.1f} МБ/с, {left}",
                                   state="active", speed=int(speed))
            return True
        match = RE_FILE_ERROR.fullmatch(value)
        if match:
            job.files.setdefault(match[1], dict(percent=0, detail="", state="error"))["state"] = "error"
            return True
        match = RE_FILE.fullmatch(value)
        if match:
            info = job.files.setdefault(match[1], dict(percent=0, detail="", state="active"))
            info["percent"] = int(match[2])
            info["state"] = "done" if info["percent"] >= 100 else "active"
            job.got_files = job.got_files or info["percent"] >= 100
            return True
        match = RE_PROGRESS.fullmatch(value)
        if match:
            job.done, job.total = map(int, match.groups())
            for info in job.files.values():
                if info["state"] == "done":
                    info["state"] = "finished"
            return True
        match = RE_YTDLP.search(value)
        if match:
            percent = float(match[1])
            detail = f"{match[2]}, ещё {match[3]}" if match[2] else ""
            speed = 0
            if match[2]:
                found = RE_SPEED.match(match[2])
                if found:
                    speed = int(float(found[1]) * UNITS.get(found[2].lower(), 1))
            job.files["file"] = dict(percent=percent, detail=detail, state="done" if percent >= 100 else "active",
                                     speed=speed)
            job.got_files = job.got_files or percent >= 100
            return True
        match = RE_ITEM.search(value)
        if match:
            job.done, job.total = int(match[1]) - 1, int(match[2])
            job.files.pop("file", None)
        match = RE_DEST.search(value.strip())
        if match:
            self._remember_path(job, match[1].strip())
        if match and (job.title == job.label or job.total > 1):
            if job.total <= 1:
                job.title = Path(match[1]).stem[:90]
        match = RE_TITLE.fullmatch(value)
        if match and job.uses_browser and not value.startswith(("[", " ")):
            job.title = value.strip()
        return False

    @staticmethod
    def _remember_path(job, path):
        if path and path not in job.paths:
            job.paths.append(path)

    @staticmethod
    def overall(job):
        active = [info["percent"] for info in job.files.values() if info["state"] == "active"]
        if job.total:
            partial = sum(active) / 100 if active else 0
            return min(100.0, 100 * (job.done + partial) / job.total)
        if active:
            return float(max(active))
        done = [info for info in job.files.values() if info["state"] == "done"]
        return 100.0 if done else job.percent

    def on_error(self, job, error):
        if error == QProcess.ProcessError.FailedToStart:
            job.state = "error"
            job.note = "не удалось запустить обработчик"
            self.log.emit(f"✗ {job.title}: не удалось запустить процесс.\n")
            self.listChanged.emit()
            self.fill()

    def on_finished(self, job, code):
        if job.reader:
            job.reader.flush()
        self._dirty.pop(job.id, None)
        job.process = None
        for info in job.files.values():
            if info["state"] == "active":
                info["state"] = "stopped"
        if job.state == "stopping" and job.cancel:
            if job in self.jobs:
                self.jobs.remove(job)
            job.state = "cancelled"
            if self.history is not None:
                self.history.finished(job)
            self.log.emit(f"✕ {job.title}: отменено. Уже скачанное осталось в папке.\n")
            self.status.emit("Загрузка отменена")
            self.listChanged.emit()
            self.fill()
            return
        if job.state == "stopping":
            job.state = "paused"
            self.log.emit(f"⏸ {job.title}: пауза. Скачанное сохранено.\n")
            self.status.emit(f"На паузе: {job.title}")
        elif code == 0:
            job.state = "done"
            job.percent = 100.0
            self.log.emit(f"✓ {job.title}: готово.\n")
            self.status.emit(f"Скачано: {job.title}")
        elif code == 3:
            job.state = "browser"
            self.status.emit("Сайт просит проверку: включи браузер «Окно» в настройках и повтори")
        else:
            job.state = "error"
            self.status.emit(f"Ошибка: {job.title}")
            self.log.emit(f"✗ {job.title}: завершилось с ошибкой ({code}).\n")
        if self.history is not None:
            self.history.finished(job)
        self.jobFinished.emit(job)
        self.listChanged.emit()
        if job.state != "paused":
            self.fill()

    # ------------------------------------------------------------- persistence
    def save_unfinished(self):
        unfinished = [job for job in self.jobs if job.state in ("running", "stopping", "paused")] + self.pending
        self.settings["unfinished"] = [job.to_dict() for job in unfinished]
        self.settings.save()

    def restore_unfinished(self):
        for data in self.settings.get("unfinished", []) or []:
            try:
                job = Job.from_dict(data)
            except (KeyError, TypeError):
                continue
            if job.command and Path(job.command[0]).exists():
                self.pending.append(job)
        self.settings["unfinished"] = []
        if self.pending:
            self.queue_paused = True
        return len(self.pending)

    def shutdown(self):
        self.closing = True
        self.save_unfinished()
        for job in self.running():
            if job.process is not None:
                kill_tree(job.process.processId())
