import ctypes
import os
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QLabel, QMainWindow, QMenu, QMessageBox, QStackedWidget, QStatusBar,
                               QSystemTrayIcon, QHBoxLayout, QVBoxLayout, QWidget)

from .. import APP_NAME, VERSION, theme
from ..core.jobs import Job, JobManager
from ..core.history import History, Watched
from ..core.settings import Settings
from ..core.sources import Request, has_extractor, source_for
from ..core.subscriptions import archive_path, new_subscription
from ..workers import PACKAGE_DIR, ROOT_DIR, find_ffmpeg, worker_command
from .downloads import DownloadsPage
from .pages import ConverterPage, HistoryPage, LibraryPage, LogPage, SearchPage, SettingsPage, SubscriptionsPage
from .widgets import NavButton


def asset(name):
    for base in (PACKAGE_DIR / "assets", ROOT_DIR / "perfora" / "assets"):
        if (base / name).is_file():
            return str(base / name)
    return ""


class MainWindow(QMainWindow):
    updateFound = Signal(object, str)      # info or None, error text
    updateProgress = Signal(int)
    updateReady = Signal(object, str)      # installer path or None, error text

    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.history = History()
        self.watched = Watched(self.settings)
        self.jobs = JobManager(self.settings, self)
        self.jobs.history = self.history
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(asset("perfora.ico")))
        self.resize(1000, 680)
        self.setMinimumSize(780, 540)

        root = QWidget()
        root.setObjectName("Root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(root)

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 16, 12, 12)
        side.setSpacing(2)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setToolTip(f"{APP_NAME} {VERSION}")
        pixmap = QPixmap(asset("logo_88.png"))
        if not pixmap.isNull():
            ratio = self.devicePixelRatioF() or 1.0
            scaled = pixmap.scaled(int(32 * ratio), int(32 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            logo.setPixmap(scaled)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        brand_name = QLabel(APP_NAME)
        brand_name.setObjectName("BrandName")
        brand_version = QLabel(VERSION)
        brand_version.setObjectName("BrandVersion")
        names.addWidget(brand_name)
        names.addWidget(brand_version)
        brand.addLayout(names, 1)
        side.addLayout(brand)
        side.addSpacing(18)

        self.stack = QStackedWidget()
        self.log_page = LogPage(self)
        self.downloads = DownloadsPage(self)
        pages = [
            ("download", "Загрузки  Ctrl+1", self.downloads),
            ("search", "Поиск  Ctrl+2", SearchPage(self)),
            ("subscriptions", "Подписки  Ctrl+3", SubscriptionsPage(self)),
            ("library", "Библиотека  Ctrl+4", LibraryPage(self)),
            ("history", "История  Ctrl+5", HistoryPage(self)),
            ("convert", "Конвертер  Ctrl+6", ConverterPage(self)),
            ("settings", "Настройки  Ctrl+7", SettingsPage(self)),
            ("log", "Журнал  Ctrl+8", self.log_page),
        ]
        self.pages = {}
        self.nav = []
        for index, (glyph, title, page) in enumerate(pages):
            self.stack.addWidget(page)
            item = NavButton(glyph, title)
            item.clicked.connect(lambda _=False, i=index: self.go(i))
            if glyph == "settings":
                side.addStretch(1)
            side.addWidget(item)
            self.nav.append(item)
            self.pages[glyph] = index
            QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self, activated=lambda i=index: self.go(i))
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)

        bar = QStatusBar()
        self.status_label = QLabel("Готово")
        self.status_label.setContentsMargins(10, 0, 0, 0)
        bar.addWidget(self.status_label, 1)
        self.folder_label = QLabel()
        self.folder_label.setContentsMargins(0, 0, 10, 0)
        self.folder_label.setToolTip("Открыть папку загрузок")
        self.folder_label.linkActivated.connect(lambda _link: self.open_path(self.settings["folder"]))
        bar.addPermanentWidget(self.folder_label)
        self.update_link = QLabel()
        self.update_link.linkActivated.connect(lambda _link: self.start_update())
        self.update_link.hide()
        bar.addPermanentWidget(self.update_link)
        self.setStatusBar(bar)
        self.update_info = None
        self.update_busy = False
        self.updateFound.connect(self.on_update_found)
        self.updateProgress.connect(lambda value: self.update_state(f"Скачиваю обновление… {value}%"))
        self.updateReady.connect(self.on_update_ready)

        self.tray = QSystemTrayIcon(QIcon(asset("perfora.ico")), self)
        self.tray.setToolTip(APP_NAME)
        self.tray.activated.connect(self.on_tray)
        tray_menu = QMenu(self)
        tray_menu.addAction("Открыть Perfora", self.bring_to_front)
        tray_menu.addAction("Пауза для всех загрузок", self.jobs.pause_all)
        tray_menu.addAction("Открыть папку загрузок", lambda: self.open_path(self.settings["folder"]))
        tray_menu.addSeparator()
        tray_menu.addAction("Выход", self.close)
        self.tray.setContextMenu(tray_menu)
        self.tray.show()
        self.jobs.jobFinished.connect(self.notify_finished)
        self.jobs.jobFinished.connect(self.refresh_history)
        self.jobs.changed.connect(lambda _job: self.update_title())
        self._last_clip = ""
        geometry = self.settings.get("geometry")
        if geometry:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
            except (TypeError, ValueError):
                pass

        self.jobs.log.connect(self.log)
        self.jobs.status.connect(self.status)
        self.jobs.listChanged.connect(self.update_badges)
        self.go(0)

        restored = self.jobs.restore_unfinished()
        if restored:
            self.status(f"Незавершённых загрузок: {restored}. Нажми «Продолжить очередь» в «Загрузках».")
            self.downloads.rebuild()
        self.update_badges()

        self.timer = QTimer(self)
        self.timer.setInterval(10 * 60 * 1000)
        self.timer.timeout.connect(self.check_subscriptions)
        self.timer.start()
        QTimer.singleShot(8000, self.check_subscriptions)
        QTimer.singleShot(15000, lambda: self.check_update(quiet=True))
        # Warm up yt-dlp's site list in the background so the first pasted link is recognised instantly.
        # Started a moment after the window appears, so it does not slow down the first paint.
        QTimer.singleShot(1500, lambda: threading.Thread(
            target=has_extractor, args=("https://example.org/x",), daemon=True).start())

    @property
    def ffmpeg(self):
        """Looked up on first use, not at startup."""
        if not hasattr(self, "_ffmpeg"):
            self._ffmpeg = find_ffmpeg()
        return self._ffmpeg

    def on_tray(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.bring_to_front()

    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------- shell
    def showEvent(self, event):
        super().showEvent(event)
        try:  # dark Windows title bar
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 20, ctypes.byref(value), 4)
        except (AttributeError, OSError):
            pass

    def go(self, index):
        self.stack.setCurrentIndex(index)
        for position, item in enumerate(self.nav):
            item.setChecked(position == index)
        page = self.stack.widget(index)
        if hasattr(page, "shown"):
            page.shown()

    def update_badges(self):
        running = len(self.jobs.running())
        self.nav[self.pages["download"]].set_badge(running or "")
        self.folder_label.setText(f'<a href="open" style="color:{theme.SCREEN_DIM}; text-decoration:none">'
                                  f'{self.settings["folder"]}</a>')
        self.update_title()

    def update_title(self):
        running = self.jobs.running()
        if running:
            percent = sum(job.percent for job in running) / len(running)
            title = f"{percent:.0f}% — {APP_NAME}"
            speed = self.jobs.total_speed()
            tip = f"{APP_NAME}: качается {len(running)}, {percent:.0f}%" + (
                f", {speed / 1048576:.1f} МБ/с" if speed else "")
        else:
            title = tip = APP_NAME
        if self.windowTitle() != title:
            self.setWindowTitle(title)
        if self.tray.toolTip() != tip:
            self.tray.setToolTip(tip)

    def refresh_history(self, _job=None):
        page = self.stack.currentWidget()
        if isinstance(page, HistoryPage):
            page.render()
        self.downloads.shown()

    def notify_finished(self, job):
        if job.state not in ("done", "error"):
            return
        QApplication.alert(self)
        if not self.isActiveWindow() and self.tray.isVisible():
            text = "Скачано" if job.state == "done" else "Не удалось скачать"
            self.tray.showMessage(text, job.title, QIcon(asset("perfora.ico")), 6000)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.offer_clipboard_link()

    def offer_clipboard_link(self):
        """Copied a link in the browser and switched here — it is already in the field."""
        text = QGuiApplication.clipboard().text().strip()
        if (not text.startswith("http") or " " in text or text == self._last_clip
                or self.downloads.url.text().strip() or text in self.settings.get("history", [])[:1]):
            return
        self._last_clip = text
        self.go(self.pages["download"])
        self.downloads.set_url(text)
        self.downloads.url.selectAll()
        self.status("Ссылка из буфера обмена вставлена")

    def log(self, text):
        self.log_page.write(text)

    def status(self, text):
        self.status_label.setText(text)

    # ------------------------------------------------------------- actions used by pages
    def open_path(self, path):
        try:
            os.startfile(str(path))
        except OSError as error:
            QMessageBox.warning(self, APP_NAME, str(error))

    def reveal(self, path):
        try:
            subprocess.Popen(["explorer", "/select,", str(Path(path))])
        except OSError:
            self.open_path(Path(path).parent)

    def open_in_downloads(self, url, title=None):
        self.go(self.pages["download"])
        self.downloads.set_url(url, title, check=True)

    def quick_download(self, url, audio_only):
        source = source_for(url)
        request = Request(url=url, folder=self.settings["folder"], audio_only=audio_only,
                          quality=self.settings.get("quality", "1080"),
                          embed_subtitles=bool(self.settings.get("embed_subtitles", True)))
        if self.ffmpeg:
            request.extra["ffmpeg"] = self.ffmpeg
        try:
            job = self.downloads.make_job(source, request)
        except ValueError as error:
            QMessageBox.warning(self, APP_NAME, str(error))
            return
        if self.jobs.add(job):
            self.status(f"Качаю: {job.title}")

    def play_next(self, files):
        """Open the first unwatched file (or the first one, if all are watched) and mark it watched."""
        files = [Path(f) for f in files]
        if not files:
            return
        target = self.watched.next_unwatched(files) or files[0]
        self.open_path(target)
        if not self.watched.is_watched(target):
            self.watched.set([target])
            self.status(f"Отмечено просмотренным: {target.stem}. Снять — правый щелчок в «Библиотеке».")

    def download_again(self, item):
        """Repeat a download from the history: same link, season, voice and quality."""
        from ..core.jobs import Job
        data = item.get("job") or {}
        command = data.get("command") or []
        if command and Path(command[0]).exists():
            job = Job.from_dict(data)
            job.auto = False
            if self.jobs.add(job):
                self.status(f"Качаю снова: {job.title}")
                self.go(self.pages["download"])
            return
        self.open_in_downloads(item["url"], item.get("title"))

    def convert_files(self, files):
        index = self.pages["convert"]
        page = self.stack.widget(index)
        page.add([str(f) for f in files])
        self.go(index)

    def install_chromium(self):
        job = Job("Установка Chromium для Rezka", worker_command("playwright") + ["install", "chromium"],
                  "Playwright")
        if self.jobs.add(job):
            self.go(self.pages["log"])

    def tidy_downloads(self):
        folder = self.settings["folder"]
        if not Path(folder).is_dir():
            self.status(f"Папка загрузок не найдена: {folder}")
            return
        job = Job("Упаковка скачанного", worker_command("tidy") + [folder], "Perfora")
        if self.jobs.add(job):
            self.go(self.pages["log"])

    # ------------------------------------------------------------- subscriptions
    def subscribe(self, source, request, title):
        item = new_subscription(title, request.url, source.name, request)
        item["source_title"] = source.describe(request.url)
        self.settings.setdefault("subscriptions", []).append(item)
        self.settings.save()
        self.status(f"Слежу за новыми: {title}")

    def subscription_job(self, item):
        source = source_for(item["url"])
        if source is None:
            return None
        request = Request(url=item["url"], folder=item.get("folder") or self.settings["folder"],
                          season=int(item.get("season", 1)), voice=item.get("voice", ""),
                          quality=item.get("quality", "1080"), audio_only=item.get("audio_only", False),
                          browser=self.settings.get("browser", "background"),
                          episode_workers=int(self.settings.get("episode_workers", 1)),
                          embed_subtitles=bool(self.settings.get("embed_subtitles", True)))
        if source.name == "ytdlp":
            request.extra["archive"] = archive_path(item)
        if source.name == "browser":
            from ..core.sources import PLAYER_KINDS
            PLAYER_KINDS.setdefault(item["url"].strip(), "series")
            request.extra["follow"] = True          # new seasons too, not only new episodes
        if self.ffmpeg:
            request.extra["ffmpeg"] = self.ffmpeg
        job = self.downloads.make_job(source, request)
        job.title = f"{item['title']} (проверка новых)"
        job.auto = True
        return job

    def check_subscription(self, item):
        try:
            job = self.subscription_job(item)
        except ValueError as error:
            self.log(f"Подписка «{item['title']}»: {error}\n")
            return
        if job and self.jobs.add(job):
            item["last_check"] = time.time()
            self.settings.save()

    def check_subscriptions(self, force=False):
        hours = float(self.settings.get("check_hours", 6))
        for item in self.settings.get("subscriptions", []):
            if not item.get("enabled", True):
                continue
            if force or time.time() - item.get("last_check", 0) >= hours * 3600:
                self.check_subscription(item)
        page = self.stack.currentWidget()
        if isinstance(page, SubscriptionsPage):
            page.shown()

    # ------------------------------------------------------------- updates
    def update_state(self, text):
        """The update line in Settings and the status bar say the same thing."""
        self.status(text)
        page = self.stack.widget(self.pages["settings"])
        if hasattr(page, "update_text"):
            page.update_text(text, self.update_info)

    def check_update(self, quiet=False):
        from ..core import updater
        if self.update_busy:
            return
        if quiet:
            if not self.settings.get("auto_update", True):
                return
            if time.time() - self.settings.get("update_checked", 0) < 6 * 3600:
                return
        self.update_busy = True
        self._quiet_check = quiet
        if not quiet:
            self.update_state("Проверяю обновления…")

        def work():
            try:
                self.updateFound.emit(updater.latest(), "")
            except Exception as error:  # noqa: BLE001 — no network, GitHub down: say so, nothing breaks
                self.updateFound.emit(None, str(error))
        threading.Thread(target=work, daemon=True).start()

    def on_update_found(self, info, error):
        from ..core import updater
        self.update_busy = False
        self.settings["update_checked"] = time.time()
        self.settings.save()
        if info is None:
            if not self._quiet_check:
                self.update_state(f"Не удалось проверить обновления: {error}")
            return
        if not updater.is_newer(info["version"]):
            self.update_info = None
            if not self._quiet_check:
                self.update_state(f"У тебя последняя версия, {VERSION}")
            return
        self.update_info = info
        self.update_link.setText(f'<a href="update" style="color:{theme.TUNGSTEN}; text-decoration:none">'
                                 f'Доступна {info["version"]} — обновить</a>')
        self.update_link.show()
        self.update_state(f"Доступна версия {info['version']}")
        if self._quiet_check and self.tray.isVisible():
            self.tray.showMessage("Perfora", f"Доступна версия {info['version']}. Обнови в «Настройках» "
                                             "или по ссылке внизу окна.", QIcon(asset("perfora.ico")), 6000)

    def start_update(self):
        from ..core import updater
        if self.update_busy or self.update_info is None:
            return
        if not updater.CAN_INSTALL:
            self.update_state("Обновление ставится только в установленной программе, не из исходников.")
            return
        if self.jobs.running():
            answer = QMessageBox.question(self, APP_NAME, "Идут загрузки. Поставить их на паузу и обновиться?\n"
                                                          "После обновления их можно будет продолжить.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.update_busy = True
        info = self.update_info

        def work():
            try:
                self.updateReady.emit(updater.download(info, self.updateProgress.emit), "")
            except Exception as error:  # noqa: BLE001
                self.updateReady.emit(None, str(error))
        threading.Thread(target=work, daemon=True).start()
        self.update_state("Скачиваю обновление…")

    def on_update_ready(self, setup, error):
        from ..core import updater
        self.update_busy = False
        if setup is None:
            self.update_state(f"Не удалось скачать обновление: {error}")
            return
        self.update_state("Ставлю обновление, Perfora сейчас перезапустится…")
        self.jobs.shutdown()
        self.settings["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.save()
        updater.install(setup)
        self.tray.hide()
        QApplication.quit()

    # ------------------------------------------------------------- close
    def closeEvent(self, event):
        if self.jobs.running():
            answer = QMessageBox.question(
                self, APP_NAME, "Поставить загрузки на паузу и закрыть?\n"
                                "В следующий раз их можно будет продолжить.")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.jobs.shutdown()
        self.settings["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.save()
        self.tray.hide()
        event.accept()
