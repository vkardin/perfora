import os
import re
import threading
from pathlib import Path

import json

from PySide6.QtCore import QStringListModel, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QPixmap, QShortcut
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
                               QListWidget, QMessageBox, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .. import theme
from ..core.jobs import Job
from ..core.runner import OneShot
from ..core.sources import PLAYER_KINDS, Request, has_extractor, source_for, source_for_now, valid_folder
from .widgets import EmptyDownloads, FilmStrip, Row, button, icon_button, label, page_header


class JobRow(Row):
    def __init__(self, page, job):
        super().__init__(name="Job")
        self.page, self.job = page, job
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 18, 0, 12)
        outer.setSpacing(10)
        layout = QGridLayout()
        layout.setContentsMargins(theme.MARGIN, 0, theme.MARGIN - 8, 0)
        layout.setHorizontalSpacing(12)
        layout.setVerticalSpacing(6)
        self.title = label(job.title, "JobTitle", wrap=True)
        self.meta = label("", "MediaMeta")
        self.percent = label("", "Percent")
        self.percent.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.strip = FilmStrip()
        self.files = label("", "Hint")
        actions = QHBoxLayout()
        actions.setSpacing(2)
        self.pause = icon_button("pause", "Пауза", lambda: page.ctx.jobs.pause(self.job))
        self.resume = icon_button("play", "Продолжить", lambda: page.ctx.jobs.resume(self.job))
        self.folder = icon_button("folder", "Открыть папку", lambda: page.open_folder(self.job.folder))
        self.cancel = icon_button("cancel", "Отменить загрузку", lambda: page.ctx.jobs.cancel(self.job), danger=True)
        self.dismiss = icon_button("cancel", "Убрать из списка", lambda: page.ctx.jobs.dismiss(self.job))
        for widget in (self.pause, self.resume, self.folder, self.cancel, self.dismiss):
            actions.addWidget(widget)
        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(self.title)
        head.addWidget(self.meta)
        layout.addLayout(head, 0, 0)
        layout.addWidget(self.percent, 0, 1)
        layout.addLayout(actions, 0, 2)
        layout.setColumnStretch(0, 1)
        self.files.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        outer.addLayout(layout)
        outer.addWidget(self.strip)
        outer.addWidget(self.files)
        self.on_double_click = lambda: page.open_folder(self.job.folder) if self.job.folder else None
        self.setToolTip("Двойной щелчок — открыть папку")
        self.refresh()

    def refresh(self):
        job = self.job
        self.title.setText(job.title)
        state_text = {
            "queued": "в очереди", "running": "", "stopping": "останавливаю…", "paused": "на паузе",
            "done": "", "error": "ошибка, подробности в журнале",
            "browser": "сайт просит проверку: включи «Окно» в настройках",
        }[job.state]
        parts = [job.source]
        if job.total > 1:
            unit = "серий" if job.uses_browser else "видео"
            parts.append(f"{job.done} из {job.total} {unit}")
        elif job.state == "running" and not job.files:
            parts.append("подключаюсь…")
        if state_text:
            parts.append(state_text)
        if job.note:
            parts.append(job.note)
        self.meta.setText(", ".join(part for part in parts if part))
        self.percent.setText("готово" if job.state == "done" else f"{job.percent:.0f}%")
        tone = {"done": "done", "error": "error", "browser": "error", "paused": "paused"}.get(job.state, "")
        if self.percent.property("tone") != tone:
            self.percent.setProperty("tone", tone)
            self.percent.style().unpolish(self.percent)
            self.percent.style().polish(self.percent)
        self.strip.set_frames(job.frames(), paused=job.state in ("paused", "stopping"), numbered=job.total > 1,
                              tall=job.state != "done")
        active = [(name, info) for name, info in job.files.items() if info["state"] == "active"]
        lines = []
        for name, info in active[-3:]:
            shown = "" if name == "file" else f"{name}  "
            lines.append(f"{shown}{info['percent']:.0f}%  {info['detail']}".strip())
        self.files.setText("\n".join(lines))
        self.files.setVisible(bool(lines))
        running = job.state == "running"
        self.pause.setVisible(running)
        self.cancel.setVisible(job.active)
        self.resume.setVisible(job.state in ("paused", "error", "browser"))
        self.resume.setToolTip("Продолжить" if job.state == "paused" else "Повторить")
        self.folder.setVisible(bool(job.folder))
        self.dismiss.setVisible(not job.active)


class DownloadsPage(QWidget):
    resolved = Signal(str)          # yt-dlp's site list answered for this link (from a helper thread)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("Page")
        self.rows = {}
        self.check = None
        self.voices = []
        self.source = None
        self.catalog = None          # what the last check of a player page found (engines/players.summary)
        self.network = QNetworkAccessManager(self)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("Lamp")
        box = QVBoxLayout(bar)
        box.setContentsMargins(theme.MARGIN, 18, theme.MARGIN, 20)
        box.setSpacing(12)
        box.addLayout(page_header("Загрузки"))
        top = QHBoxLayout()
        top.setSpacing(8)
        self.url = QLineEdit()
        self.url.setObjectName("Omnibox")
        self.url.setPlaceholderText("Вставь ссылку на фильм, сериал, видео или плейлист")
        self.url.setClearButtonEnabled(True)
        self._url_timer = QTimer(self)
        self._url_timer.setSingleShot(True)
        self._url_timer.setInterval(180)
        self._url_timer.timeout.connect(lambda: self.on_url(self.url.text()))
        self.url.textChanged.connect(lambda _text: self._url_timer.start())
        self.url.textChanged.connect(self.reset_for_new_link)
        self.url.returnPressed.connect(self.on_enter)
        QShortcut(QKeySequence("Escape"), self.url, activated=self.url.clear)
        self.setAcceptDrops(True)
        self._last_link = ""
        self.completer = QCompleter(QStringListModel([], self), self)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.url.setCompleter(self.completer)
        top.addWidget(self.url, 1)
        top.addWidget(icon_button("paste", "Вставить из буфера", self.paste, colour=theme.LAMP_INK))
        self.check_button = button("Проверить", self.run_check,
                                   tip="Узнать озвучки, серии или состав плейлиста")
        top.addWidget(self.check_button)
        self.download_button = button("Скачать", self.download_now, "Primary")
        top.addWidget(self.download_button)
        box.addLayout(top)

        self.options_row = QWidget()
        rows = QVBoxLayout(self.options_row)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        options = QHBoxLayout()
        options.setSpacing(12)
        extras = QHBoxLayout()
        extras.setSpacing(14)
        rows.addLayout(options)
        rows.addLayout(extras)
        self.tag = label("", "Field")
        self.season = self._spin("Сезон")
        self.season[1].valueChanged.connect(lambda _value: self.show_found())
        self.start = self._spin("С серии")
        self.voice = QComboBox()
        self.voice.setEditable(True)
        self.voice.setMinimumWidth(260)
        self.voice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.voice.lineEdit().setPlaceholderText("нажми «Проверить»")
        self.voice_box = self._field("Озвучка", self.voice, grow=True)
        self.quality = QComboBox()
        self.quality.setEditable(True)
        self.quality.addItems(["2160", "1440", "1080", "720", "480", "360"])
        self.quality.setCurrentText(str(ctx.settings.get("quality", "1080")))
        self.quality.setFixedWidth(92)
        self.quality_box = self._field("Качество", self.quality)
        self.audio = QCheckBox("Только звук")
        self.follow = QCheckBox("Следить за новыми")
        self.follow.setToolTip("Добавить в «Подписки»: новые серии и сезоны будут скачиваться сами")
        for widget in (self.season[0], self.start[0]):
            options.addWidget(widget)
        options.addWidget(self.voice_box, 1)
        options.addWidget(self.quality_box)
        extras.addWidget(self.tag)
        extras.addWidget(self.audio)
        extras.addWidget(self.follow)
        extras.addStretch(1)
        extras.addWidget(button("В очередь", self.download_later, "Quiet",
                                "Скачать позже, когда освободится слот"))
        box.addWidget(self.options_row)
        self.found = QFrame()
        found = QHBoxLayout(self.found)
        found.setContentsMargins(0, 0, 0, 0)
        found.setSpacing(14)
        self.found_poster = label("", "FoundPoster")
        self.found_poster.setFixedSize(48, 70)
        self.found_poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        found.addWidget(self.found_poster)
        found_text = QVBoxLayout()
        found_text.setSpacing(4)
        self.found_title = label("", "FoundTitle", wrap=True)
        self.found_meta = label("", "FoundMeta", wrap=True)
        found_text.addStretch(1)
        found_text.addWidget(self.found_title)
        found_text.addWidget(self.found_meta)
        found_text.addStretch(1)
        found.addLayout(found_text, 1)
        self.found.hide()
        box.addWidget(self.found)
        self.hint = label("", "Hint", wrap=True)
        box.addWidget(self.hint)
        outer.addWidget(bar)

        self.head = QWidget()
        head = QHBoxLayout(self.head)
        head.setContentsMargins(theme.MARGIN, 12, theme.MARGIN - 8, 0)
        self.slots = label("", "Hint")
        head.addWidget(self.slots)
        head.addStretch(1)
        self.clear_done = button("Убрать готовые", ctx.jobs.dismiss_finished, "Quiet",
                                 "Убрать из списка скачанное (файлы останутся в папке)")
        head.addWidget(self.clear_done)
        self.pause_all = button("Пауза для всех", ctx.jobs.pause_all, "Quiet")
        head.addWidget(self.pause_all)
        outer.addWidget(self.head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 0, 12)
        self.list.setSpacing(0)
        self.empty = EmptyDownloads()
        self.list.addWidget(self.empty)
        self.list.addStretch(1)
        self.scroll.setWidget(holder)
        outer.addWidget(self.scroll, 1)

        self.queue_box = QWidget()
        queue = QVBoxLayout(self.queue_box)
        queue.setContentsMargins(theme.MARGIN, 12, theme.MARGIN, 12)
        queue.setSpacing(8)
        queue_head = QHBoxLayout()
        self.queue_title = label("Очередь", "Section")
        queue_head.addWidget(self.queue_title)
        queue_head.addStretch(1)
        self.queue_remove = button("Убрать", self.remove_pending, "Quiet")
        self.queue_remove.setEnabled(False)
        queue_head.addWidget(self.queue_remove)
        self.queue_start = button("Запустить очередь", ctx.jobs.start_queue)
        queue_head.addWidget(self.queue_start)
        queue.addLayout(queue_head)
        self.queue_list = QListWidget()
        self.queue_list.setToolTip("Двойной щелчок — начать сейчас")
        self.queue_list.itemDoubleClicked.connect(lambda _item: self.start_pending_now())
        self.queue_list.currentRowChanged.connect(lambda row: self.queue_remove.setEnabled(row >= 0))
        queue.addWidget(self.queue_list)
        outer.addWidget(self.queue_box)

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.download_now)
        ctx.jobs.listChanged.connect(self.rebuild)
        ctx.jobs.changed.connect(self.refresh_job)
        self.resolved.connect(self._on_resolved)
        self._resolving = set()
        self.on_url("")
        self.rebuild()

    # ---------------------------------------------------------------- form
    def _field(self, caption, widget, grow=False):
        box = QWidget()
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(label(caption, "Field"))
        layout.addWidget(widget, 1 if grow else 0)
        return box

    def _spin(self, caption):
        spin = QSpinBox()
        spin.setRange(1, 999)
        spin.setFixedWidth(64)
        spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return self._field(caption, spin), spin

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        data = event.mimeData()
        text = data.urls()[0].toString() if data.hasUrls() else data.text()
        if text.strip().startswith("http"):
            self.url.setText(text.strip())
            self.url.setFocus()

    def reset_for_new_link(self, text):
        """A different page means the old voice list no longer applies."""
        key = text.strip().split("#")[0]
        if key != self._last_link:
            self._last_link = key
            if self.voice.count():
                self.voice.clear()
                self.voice.setEditText("")
            if self.catalog is not None:
                self.catalog = None
                self.season[1].setRange(1, 999)
            self.found.hide()

    def shown(self):
        urls = list(dict.fromkeys(item["url"] for item in self.ctx.history.items))[:300]
        if urls != self.completer.model().stringList():
            self.completer.model().setStringList(urls)

    def already(self, items):
        """«Уже качал: сезон 1, вчера в 21:40 — файлы удалены». Helps after deleting or forgetting."""
        from .pages import day
        parts = []
        for item in items[:3]:
            what = f"сезон {item['season']}" if item.get("season") and item.get("kind") == "series" else ""
            when = day(item.get("done_at") or item.get("updated"))
            state = {"done": "", "error": "с ошибкой", "cancelled": "отменено", "paused": "на паузе"}.get(
                item.get("state"), "")
            parts.append(", ".join(part for part in (what, when, state) if part))
        return "Уже качал: " + "; ".join(parts) + ". Скачанное пропустится, недостающее докачается."

    def say(self, text, error=False):
        """Inline message under the link field instead of a modal dialog."""
        self.hint.setProperty("error", bool(error))
        self.hint.style().unpolish(self.hint)
        self.hint.style().polish(self.hint)
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    def on_enter(self):
        self.on_url(self.url.text())
        needs_voice = self.source is not None and (
            (self.source.name == "rezka" and not self.voice.currentText().split(" — ")[0].strip().isdecimal())
            or (self.source.name == "browser" and self.catalog is None))
        if needs_voice:
            self.run_check()
        else:
            self.download_now()

    def paste(self):
        text = QGuiApplication.clipboard().text().strip()
        if text:
            self.url.setText(text)
            self.url.setFocus()

    def set_url(self, url, title=None, check=False):
        self.url.setText(url)
        self.on_url(url)
        if title:
            self.say(f"Выбрано: {title}")
        if check and self.source is not None and self.source.name in ("rezka", "browser"):
            self.run_check()

    def _resolve_later(self, text):
        """Ask yt-dlp about the site in the background; the field stays responsive meanwhile."""
        if text in self._resolving:
            return
        self._resolving.add(text)

        def work():
            has_extractor(text)
            self.resolved.emit(text)
        threading.Thread(target=work, daemon=True).start()

    def _on_resolved(self, text):
        self._resolving.discard(text)
        if self.url.text().strip() == text:
            self.on_url(text)

    def on_url(self, text):
        text = text.strip()
        self.source, certain = source_for_now(text) if text.startswith("http") else (None, True)
        if not certain:
            self._resolve_later(text)
        options = self.source.options if self.source else ()
        is_film = self.source is not None and self.source.kind(text) == "film"
        self.season[0].setVisible("season" in options and not is_film)
        self.start[0].setVisible("start" in options and not is_film)
        self.voice_box.setVisible("voice" in options)
        self.quality_box.setVisible("quality" in options)
        self.options_spacer_fix()
        self.audio.setVisible("audio" in options)
        self.follow.setVisible(self.source is not None and not is_film)
        self.tag.setVisible(self.source is not None)
        if self.source:
            self.tag.setText(self.source.describe(text))
        hints = {
            None: "",
            "rezka": "Сначала «Проверить», чтобы выбрать озвучку. Уже скачанные серии пропускаются.",
            "ytdlp": "Плейлисты и каналы качаются целиком; «С серии» — с какого видео начать.",
            "browser": "«Проверить» прочитает плеер сайта: сезоны, серии и озвучки. Реклама не скачивается.",
        }
        hint = hints[self.source.name if self.source else None]
        seen = self.ctx.history.for_url(text) if self.source else []
        if seen:
            hint = (self.already(seen) + "\n" + hint).strip()
        self.say(hint)
        self.options_row.setVisible(self.source is not None)
        self.start[1].setToolTip("Номер серии" if self.source and self.source.name in ("rezka", "browser")
                                 else "Номер видео в плейлисте")

    def options_spacer_fix(self):
        """Without the voice field the first row keeps its fields on the left instead of spreading out."""
        layout = self.options_row.layout().itemAt(0).layout()
        voice_index = layout.indexOf(self.voice_box)
        layout.setStretch(voice_index, 1 if self.voice_box.isVisibleTo(self.options_row) else 0)
        if layout.count() and layout.itemAt(layout.count() - 1).spacerItem() is None:
            layout.addStretch(0)
        last = layout.count() - 1
        layout.setStretch(last, 0 if self.voice_box.isVisibleTo(self.options_row) else 1)

    def request(self):
        url = self.url.text().strip()
        if not url.startswith("http"):
            raise ValueError("Вставь ссылку, которая начинается с http.")
        source = source_for(url)
        if source is None:
            raise ValueError("Не понимаю эту ссылку.")
        settings = self.ctx.settings
        request = Request(url=url, folder=valid_folder(settings["folder"]), season=self.season[1].value(),
                          start=self.start[1].value(), voice=self.voice.currentText(),
                          quality=self.quality.currentText(), audio_only=self.audio.isChecked(),
                          browser=settings.get("browser", "background"),
                          episode_workers=int(settings.get("episode_workers", 1)),
                          embed_subtitles=bool(settings.get("embed_subtitles", True)))
        if self.ctx.ffmpeg:
            request.extra["ffmpeg"] = self.ctx.ffmpeg
        return source, request

    def make_job(self, source, request):
        command = source.download_command(request)
        job = Job(source.label(request), command, source.describe(request.url), source.uses_browser,
                  source.headless(request), source.kind(request.url), request.url, request.folder)
        options = source.options
        job.meta = dict(season=request.season if "season" in options and job.kind != "film" else None,
                        voice=request.voice if "voice" in options else "",
                        quality=request.quality if "quality" in options and not request.audio_only else "",
                        audio_only=bool(request.audio_only))
        return job

    def download_now(self):
        self._download(True)

    def download_later(self):
        self._download(False)

    def _download(self, now):
        try:
            source, request = self.request()
            job = self.make_job(source, request)
        except ValueError as error:
            self.say(str(error), error=True)
            if "озвучк" in str(error):
                self.run_check()
            return
        self.ctx.settings["quality"] = request.quality
        self.ctx.settings.remember_url(request.url)
        if self.follow.isChecked():
            self.ctx.subscribe(source, request, job.title)
            self.follow.setChecked(False)
        if self.ctx.jobs.add(job, start_now=now):
            self.url.clear()

    # ---------------------------------------------------------------- check
    def run_check(self):
        if self.check is not None:
            return
        try:
            source, request = self.request()
        except ValueError as error:
            self.say(str(error), error=True)
            return
        command = source.check_command(request)
        if not command:
            return
        if source.headless(request):
            command = command + ["--headless"]
        profile = None
        if source.uses_browser:
            profile = self.ctx.jobs.free_profile()
            self.ctx.jobs.reserved_profiles.add(profile)
        self.check_profile = profile
        self.voices = []
        self.check_lines = []
        self.catalog = None
        self.check = OneShot(command, profile, self)
        self.check.line.connect(self.on_check_line)
        self.check.finished.connect(self.on_check_done)
        self.check_button.setEnabled(False)
        self.check_button.setText("Проверяю…")
        self.ctx.log("\nПроверяю ссылку…\n")
        self.check.start()

    def on_check_line(self, line):
        if line.startswith("@@catalog "):
            try:
                self.catalog = json.loads(line[len("@@catalog "):])
            except ValueError:
                self.catalog = None
            return
        if line.startswith("@@"):
            return
        self.ctx.log(line + "\n")
        self.check_lines.append(line)
        if re.match(r"^\s*\d+ — ", line):
            self.voices.append(line.strip())

    def on_check_done(self, code):
        self.ctx.jobs.reserved_profiles.discard(self.check_profile)
        self.check = None
        self.check_button.setEnabled(True)
        self.check_button.setText("Проверить")
        if code != 0:
            message = ("Сайт просит проверку: включи браузер «Окно» в настройках." if code == 3
                       else "Проверка не удалась, подробности в журнале.")
            self.say(message, error=True)
            self.ctx.status(message)
            return
        if self.source and self.source.name == "rezka":
            self.voice.clear()
            self.voice.addItems(self.voices)
            title = next((line for line in self.check_lines if " — " in line and not line.startswith(" ")), "")
            self.say(f"{title.strip()}: озвучек {len(self.voices)}. Выбери нужную и нажми «Скачать»."
                     if self.voices else "Озвучки не найдены, подробности в журнале.", error=not self.voices)
            if self.voices:
                self.voice.setFocus()
                self.voice.showPopup()
        elif self.source and self.source.name == "browser" and self.catalog:
            self.apply_catalog()
        elif self.source and self.source.name == "browser":
            found = next((line for line in self.check_lines if line.startswith("{")), "")
            title = next((line.rsplit(" — ", 1)[0] for line in self.check_lines if line.endswith(" — фильм")), "")
            self.say(f"Список серий не найден, но поток из плеера пойман: {title}. Можно скачивать." if found
                     else "Поток не найден, подробности в журнале.", error=not found)
        else:
            count = sum(1 for line in self.check_lines if " — " in line)
            first = self.check_lines[0].split(" — ", 1)[-1] if self.check_lines else ""
            self.say(f"Найдено видео: {count}. {first}" if count > 1 else f"Видео: {first}")
        self.ctx.status("Проверка готова")

    def apply_catalog(self):
        """A player page was read: fill the season, episode and voice fields from what it has."""
        info = self.catalog
        url = self.url.text().strip()
        PLAYER_KINDS[url] = info["kind"]
        voice = self.voice.currentText()
        self.on_url(url)
        self.voice.clear()
        self.voice.addItems(self.voices)
        if voice and voice in self.voices:
            self.voice.setCurrentText(voice)
        if info["kind"] == "series" and info["seasons"]:
            seasons = info["seasons"]
            current = self.season[1].value()
            self.season[1].setRange(min(seasons), max(seasons))
            self.season[1].setValue(current if current in seasons else seasons[0])
        self.show_found()
        many = len(self.voices) > 1
        if info["kind"] == "series":
            self.say("Выбери сезон" + (", озвучку" if many else "") + " и с какой серии начать, потом «Скачать». "
                     "Уже скачанные серии пропустятся.")
        else:
            self.say("Выбери озвучку и нажми «Скачать»." if many else "Можно скачивать.")
        if many:
            self.voice.setFocus()
            self.voice.showPopup()

    def show_found(self):
        info = self.catalog
        if not info or self.source is None or self.source.name != "browser":
            self.found.hide()
            return
        self.found_title.setText(info.get("title") or self.source.describe(self.url.text()))
        parts = []
        voices = len(info.get("voices") or [])
        if info["kind"] == "series":
            seasons = info["seasons"]
            parts.append("Сериал")
            if len(seasons) > 1:
                parts.append(f"{len(seasons)} {plural(len(seasons), 'сезон', 'сезона', 'сезонов')}")
            count = info["episodes"].get(str(self.season[1].value()), 0)
            if count:
                parts.append(f"в сезоне {self.season[1].value()}: {count} "
                             f"{plural(count, 'серия', 'серии', 'серий')}")
        else:
            parts.append("Фильм")
        if voices:
            parts.append(f"{voices} {plural(voices, 'озвучка', 'озвучки', 'озвучек')}")
        parts.append(f"плеер {info.get('player') or '—'}")
        self.found_meta.setText(", ".join(parts))
        poster = info.get("poster") or ""
        if poster != getattr(self, "_poster_url", None):
            self._poster_url = poster
            self.found_poster.clear()
            self.found_poster.setVisible(bool(poster))
            if poster:
                request = QNetworkRequest(QUrl(poster))
                request.setRawHeader(b"Referer", self.url.text().strip().encode())
                reply = self.network.get(request)
                reply.finished.connect(lambda r=reply, u=poster: self._poster_arrived(r, u))
        self.found.show()

    def _poster_arrived(self, reply, url):
        data = bytes(reply.readAll())
        reply.deleteLater()
        if url != getattr(self, "_poster_url", None):
            return
        pixmap = QPixmap()
        if not data or not pixmap.loadFromData(data):
            self.found_poster.hide()
            return
        ratio = self.devicePixelRatioF() or 1.0
        size = self.found_poster.size() * ratio
        scaled = pixmap.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
        scaled = scaled.copy((scaled.width() - size.width()) // 2, (scaled.height() - size.height()) // 2,
                             size.width(), size.height())
        scaled.setDevicePixelRatio(ratio)
        self.found_poster.setPixmap(scaled)
        self.found_poster.show()

    # ---------------------------------------------------------------- list
    def rebuild(self):
        jobs = self.ctx.jobs
        for job_id in list(self.rows):
            if all(job.id != job_id for job in jobs.jobs):
                self.rows.pop(job_id).deleteLater()
        for index, job in enumerate(jobs.jobs):
            row = self.rows.get(job.id)
            if row is None:
                row = self.rows[job.id] = JobRow(self, job)
            self.list.insertWidget(index, row)
            row.refresh()
        self.empty.setVisible(not jobs.jobs)
        running = len(jobs.running())
        self.pause_all.setVisible(bool(running))
        self.clear_done.setVisible(any(job.state == "done" for job in jobs.jobs))
        self.head.setVisible(bool(jobs.jobs))
        self.update_speed()
        self.queue_list.clear()
        for job in jobs.pending:
            self.queue_list.addItem(job.title)
        self.queue_list.setFixedHeight(40 * min(3, max(1, len(jobs.pending))))
        self.queue_box.setVisible(bool(jobs.pending))
        self.queue_title.setText(f"Очередь, {len(jobs.pending)}")
        self.queue_start.setText("Продолжить очередь" if jobs.queue_paused else "Запустить очередь")
        self.queue_start.setEnabled(jobs.free_slots() > 0)

    def refresh_job(self, job):
        row = self.rows.get(job.id)
        if row:
            row.refresh()
        self.update_speed()

    def update_speed(self):
        jobs = self.ctx.jobs
        running = len(jobs.running())
        if not running:
            done = sum(1 for job in jobs.jobs if job.state == "done")
            self.slots.setText(f"Готово: {done}" if done else "")
            return
        text = f"Качается {running} из {jobs.settings.get('max_jobs', 3)}"
        speed = jobs.total_speed()
        if speed > 0:
            text += f", {speed / 1048576:.1f} МБ/с"
        self.slots.setText(text)

    def start_pending_now(self):
        row = self.queue_list.currentRow()
        jobs = self.ctx.jobs
        if 0 <= row < len(jobs.pending):
            job = jobs.pending.pop(row)
            jobs.queue_paused = False
            if jobs.free_slots() > 0:
                jobs.launch(job)
            else:
                jobs.pending.insert(0, job)
                self.ctx.status("Все слоты заняты: эта загрузка теперь первая в очереди")
                jobs.listChanged.emit()

    def remove_pending(self):
        row = self.queue_list.currentRow()
        if row >= 0:
            self.ctx.jobs.remove_pending(row)

    def open_folder(self, folder):
        try:
            os.startfile(Path(folder))
        except OSError as error:
            QMessageBox.warning(self, "Папка", str(error))


def plural(count, one, few, many):
    if count % 10 == 1 and count % 100 != 11:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many
