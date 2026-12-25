import hashlib
import time
import subprocess
import threading
import json
from pathlib import Path

from PySide6.QtCore import QFile, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPen, QGuiApplication, QIcon, QImageReader, QPainter, QTextCursor, QPainterPath, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox,
                               QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget)

from .. import VERSION, theme
from ..core import converter, library
from ..core.runner import OneShot
from ..core.subscriptions import when
from ..workers import DATA_DIR, worker_command
from .widgets import FilmStrip, Row, Segmented, button, icon_button, label, page_header

THUMBS = DATA_DIR / "thumbs"


def scroll_list():
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    holder = QWidget()
    layout = QVBoxLayout(holder)
    layout.setContentsMargins(0, 0, 8, 0)
    layout.setSpacing(0)
    layout.addStretch(1)
    scroll.setWidget(holder)
    return scroll, layout


def clear(layout):
    while layout.count() > 1:
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()


class Page(QWidget):
    def __init__(self, ctx, title, lead):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("Page")
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(theme.MARGIN, 18, theme.MARGIN, 14)
        self.outer.setSpacing(14)
        self.outer.addLayout(page_header(title, lead))

    def shown(self):
        pass


# --------------------------------------------------------------------- search
class SearchPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Поиск", "Найди фильм, сериал или видео по названию — без копирования ссылок.")
        top = QHBoxLayout()
        top.setSpacing(8)
        self.query = QLineEdit()
        self.query.setObjectName("Omnibox")
        self.query.setPlaceholderText("Название фильма, сериала или видео")
        self.query.returnPressed.connect(self.run)
        top.addWidget(self.query, 1)
        self.where = Segmented([("rezka", "Rezka"), ("youtube", "YouTube"), ("soundcloud", "SoundCloud")],
                               ctx.settings.get("search_source", "rezka"))
        self.where.changed.connect(lambda value: ctx.settings.update(search_source=value))
        top.addWidget(self.where)
        self.go = button("Найти", self.run, "Primary")
        top.addWidget(self.go)
        self.outer.addLayout(top)
        self.info = label("", "Hint")
        self.outer.addWidget(self.info)
        self.scroll, self.results = scroll_list()
        self.outer.addWidget(self.scroll, 1)
        self.task = None
        self.found = 0

    def run(self):
        text = self.query.text().strip()
        if not text or self.task is not None:
            return
        clear(self.results)
        self.found = 0
        source = self.where.value()
        command = worker_command("search") + [source, text]
        profile = None
        if source == "rezka":
            if self.ctx.settings.get("browser") == "visible":
                command.append("--visible")
            profile = self.ctx.jobs.free_profile()
            self.ctx.jobs.reserved_profiles.add(profile)
        self.profile = profile
        self.task = OneShot(command, profile, self)
        self.task.line.connect(self.on_line)
        self.task.finished.connect(self.on_done)
        self.go.setEnabled(False)
        self.go.setText("Ищу…")
        self.info.setText("Ищу…")
        self.task.start()

    def on_line(self, line):
        try:
            item = json.loads(line)
        except ValueError:
            self.ctx.log(line + "\n")
            return
        self.found += 1
        row = Row()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(4, 12, 4, 12)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(item["title"], "MediaTitle", wrap=True))
        if item.get("meta"):
            text.addWidget(label(item["meta"], "MediaMeta", wrap=True))
        layout.addLayout(text, 1)
        if item.get("kind") in ("series", "film"):
            layout.addWidget(button("Выбрать", lambda _=False, i=item: self.ctx.open_in_downloads(i["url"], i["title"]),
                                    "Primary"))
        else:
            layout.addWidget(button("Только звук", lambda _=False, i=item: self.ctx.quick_download(i["url"], True),
                                    "Quiet"))
            layout.addWidget(button("Скачать", lambda _=False, i=item: self.ctx.quick_download(i["url"], False),
                                    "Primary"))
        self.results.insertWidget(self.results.count() - 1, row)
        self.info.setText(f"Найдено: {self.found}")

    def on_done(self, code):
        self.ctx.jobs.reserved_profiles.discard(self.profile)
        self.task = None
        self.go.setEnabled(True)
        self.go.setText("Найти")
        if code == 3:
            self.info.setText("Rezka просит проверку. Включи браузер «Окно» в настройках и повтори поиск.")
        elif code != 0:
            self.info.setText("Поиск не удался, подробности в журнале.")
        elif not self.found:
            self.info.setText("Ничего не нашлось. Попробуй другое название или другой источник.")


# --------------------------------------------------------------- subscriptions
class SubscriptionsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Подписки", "Сериалы, каналы и плейлисты, за которыми Perfora следит. Новые серии "
                                          "и видео скачиваются сами, пока программа открыта.")
        top = QHBoxLayout()
        top.addWidget(label("Проверять каждые", "Field"))
        self.every = QComboBox()
        for hours in (1, 3, 6, 12, 24):
            self.every.addItem(f"{hours} ч", hours)
        hours = int(ctx.settings.get("check_hours", 6))
        self.every.setCurrentIndex([1, 3, 6, 12, 24].index(hours) if hours in (1, 3, 6, 12, 24) else 2)
        self.every.currentIndexChanged.connect(self.save_interval)
        top.addWidget(self.every)
        top.addStretch(1)
        top.addWidget(button("Проверить все сейчас", lambda: ctx.check_subscriptions(force=True), "Primary"))
        self.outer.addLayout(top)
        self.scroll, self.rows = scroll_list()
        self.outer.addWidget(self.scroll, 1)

    def save_interval(self):
        self.ctx.settings["check_hours"] = self.every.currentData()
        self.ctx.settings.save()

    def shown(self):
        clear(self.rows)
        subscriptions = self.ctx.settings.get("subscriptions", [])
        if not subscriptions:
            empty = label("Подписок пока нет. На странице «Загрузки» отметь «Следить за новыми» перед "
                          "скачиванием сериала, канала или плейлиста.", "Empty", wrap=True)
            self.rows.insertWidget(0, empty)
            return
        for item in subscriptions:
            row = Row()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(4, 12, 4, 12)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(label(item["title"], "MediaTitle", wrap=True))
            meta = [item.get("source_title") or item["source"], when(item.get("last_check"))]
            if not item.get("enabled", True):
                meta.append("выключено")
            text.addWidget(label(", ".join(meta), "MediaMeta"))
            layout.addLayout(text, 1)
            layout.addWidget(button("Проверить", lambda _=False, i=item: self.ctx.check_subscription(i), "Quiet"))
            toggle = button("Выключить" if item.get("enabled", True) else "Включить",
                            lambda _=False, i=item: self.toggle(i), "Quiet")
            layout.addWidget(toggle)
            layout.addWidget(icon_button("delete", "Удалить подписку", lambda _=False, i=item: self.remove(i),
                                         danger=True))
            self.rows.insertWidget(self.rows.count() - 1, row)

    def toggle(self, item):
        item["enabled"] = not item.get("enabled", True)
        self.ctx.settings.save()
        self.shown()

    def remove(self, item):
        if QMessageBox.question(self, "Подписки", f"Перестать следить за «{item['title']}»? "
                                                 "Скачанные файлы останутся.") == QMessageBox.StandardButton.Yes:
            self.ctx.settings["subscriptions"] = [s for s in self.ctx.settings["subscriptions"]
                                                  if s["id"] != item["id"]]
            self.ctx.settings.save()
            self.shown()


# --------------------------------------------------------------------- history
STATE_TEXT = {"done": "скачано", "error": "ошибка", "browser": "сайт просил проверку", "paused": "на паузе",
              "cancelled": "отменено", "running": "качается", "queued": "в очереди"}
FILTERS = (("all", "Всё"), ("series", "Сериалы"), ("film", "Фильмы"), ("video", "Видео"), ("watched", "Просмотрено"))


def day(timestamp):
    if not timestamp:
        return ""
    now = time.localtime()
    then = time.localtime(timestamp)
    if then.tm_year == now.tm_year and then.tm_yday == now.tm_yday:
        return time.strftime("сегодня в %H:%M", then)
    if then.tm_year == now.tm_year and then.tm_yday == now.tm_yday - 1:
        return time.strftime("вчера в %H:%M", then)
    return time.strftime("%d.%m.%Y", then)


class HistoryPage(Page):
    """Everything ever downloaded — it stays here when the files are deleted, ready to download again."""

    def __init__(self, ctx):
        super().__init__(ctx, "История", None)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Найти в истории")
        self.filter.setClearButtonEnabled(True)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self.render)
        self.filter.textChanged.connect(lambda _text: self._timer.start())
        top.addWidget(self.filter, 1)
        self.kind = Segmented(FILTERS, ctx.settings.get("history_filter", "all"))
        self.kind.changed.connect(self.on_kind)
        top.addWidget(self.kind)
        top.addWidget(button("Очистить", self.clear_all, "Quiet"))
        self.outer.addLayout(top)
        self.summary = label("", "Hint")
        self.outer.addWidget(self.summary)
        self.scroll, self.rows = scroll_list()
        self.outer.addWidget(self.scroll, 1)

    def shown(self):
        self.render()

    def on_kind(self, value):
        self.ctx.settings["history_filter"] = value
        self.ctx.settings.save()
        self.render()

    def files_of(self, item):
        """Video files of this download that are still on disk."""
        found = []
        for raw in item.get("paths") or []:
            path = Path(raw)
            try:
                if path.is_file():
                    found.append(path)
                elif path.is_dir():
                    found += sorted(p for p in path.iterdir() if p.suffix.lower() in library.VIDEO | library.AUDIO)
            except OSError:
                continue
        return list(dict.fromkeys(found))

    def watched_gone(self, item):
        """Watched marks survive deleting the files: count them by the recorded paths."""
        media = library.VIDEO | library.AUDIO
        total = 0
        for raw in item.get("paths") or []:
            path = Path(raw)
            total += self.ctx.watched.is_watched(path) if path.suffix.lower() in media else self.ctx.watched.under(path)
        return total

    def matches(self, item, query, kind):
        if query and query not in (item.get("title", "") + " " + item["url"]).lower():
            return False
        if kind == "series":
            return item.get("kind") == "series"
        if kind == "film":
            return item.get("kind") == "film"
        if kind == "video":
            return item.get("kind") not in ("series", "film")
        return True

    def render(self):
        clear(self.rows)
        history = self.ctx.history.items
        query = self.filter.text().strip().lower()
        kind = self.kind.value()
        shown = 0
        for item in history:
            if not self.matches(item, query, kind):
                continue
            files = self.files_of(item)
            watched = self.ctx.watched.count(files) if files else self.watched_gone(item)
            if kind == "watched" and not watched:
                continue
            shown += 1
            if shown > 300:
                break
            self.rows.insertWidget(self.rows.count() - 1, self.row(item, files, watched))
        if not history:
            self.rows.insertWidget(0, label("Здесь будет всё, что ты скачивал: ссылки, сезоны, озвучки. "
                                            "Даже если файлы потом удалишь, отсюда можно скачать заново.",
                                            "Empty", wrap=True))
        elif not shown:
            self.rows.insertWidget(0, label("Ничего не нашлось.", "Empty"))
        total = len(history)
        self.summary.setText(f"Всего записей: {total}" if total else "")

    def row(self, item, files, watched):
        row = Row()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(4, 12, 4, 12)
        layout.setSpacing(6)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(item.get("title") or item["url"], "MediaTitle", wrap=True))
        meta = [item.get("source") or ""]
        if item.get("season") and item.get("kind") == "series":
            meta.append(f"сезон {item['season']}")
        voice = (item.get("voice") or "").split(" — ", 1)[-1].strip()
        if voice:
            meta.append(voice)
        if item.get("audio_only"):
            meta.append("только звук")
        elif item.get("quality"):
            meta.append(f"{item['quality']}p")
        meta.append(day(item.get("done_at") or item.get("updated")))
        state = item.get("state", "")
        if state != "done":
            meta.append(STATE_TEXT.get(state, state))
        if item.get("paths"):
            if files:
                meta.append(f"на диске: {len(files)}" if len(files) > 1 else "файл на месте")
            elif state == "done":
                meta.append("файлы удалены")
        if watched:
            meta.append(f"просмотрено: {watched}" if len(files) != 1 else "просмотрено")
        text.addWidget(label(", ".join(part for part in meta if part), "MediaMeta", wrap=True))
        layout.addLayout(text, 1)
        if files:
            layout.addWidget(icon_button("play", "Смотреть: открыть первое непросмотренное",
                                         lambda _=False, f=files: self.ctx.play_next(f)))
            layout.addWidget(icon_button("folder", "Показать в папке",
                                         lambda _=False, f=files[0]: self.ctx.reveal(f)))
        again = "Докачать" if files and state != "done" else "Скачать снова"
        layout.addWidget(button(again, lambda _=False, i=item: self.ctx.download_again(i), "Quiet",
                                tip="Уже скачанные серии пропускаются"))
        layout.addWidget(icon_button("copy", "Скопировать ссылку", lambda _=False, i=item: self.copy(i)))
        layout.addWidget(icon_button("delete", "Убрать из истории (файлы не трогаются)",
                                     lambda _=False, i=item: self.remove(i), danger=True))
        row.on_double_click = lambda i=item: self.ctx.open_in_downloads(i["url"], i.get("title"))
        row.setToolTip(f"{item['url']}\nДвойной щелчок — вставить ссылку в «Загрузки»")
        return row

    def copy(self, item):
        QGuiApplication.clipboard().setText(item["url"])
        self.ctx._last_clip = item["url"]          # do not offer it back as a "new" link
        self.ctx.status("Ссылка скопирована")

    def remove(self, item):
        self.ctx.history.remove(item)
        self.render()

    def clear_all(self):
        if not self.ctx.history.items:
            return
        if QMessageBox.question(self, "История", "Очистить всю историю загрузок? Файлы и отметки "
                                "«просмотрено» останутся.") == QMessageBox.StandardButton.Yes:
            self.ctx.history.clear()
            self.render()


# --------------------------------------------------------------------- library
class LibraryPage(Page):
    """Poster wall: covers from the engines, otherwise a frame grabbed from the video."""
    TILE = QSize(148, 222)

    def __init__(self, ctx):
        super().__init__(ctx, "Библиотека", None)
        top = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Найти в библиотеке")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.apply_filter)
        top.addWidget(self.filter, 1)
        self.sort = QComboBox()
        for key, text in (("new", "Сначала новые"), ("name", "По названию"), ("size", "По размеру")):
            self.sort.addItem(text, key)
        self.sort.setCurrentIndex(max(0, self.sort.findData(ctx.settings.get("library_sort", "new"))))
        self.sort.currentIndexChanged.connect(self.on_sort)
        top.addWidget(self.sort)
        self.summary = label("", "Hint")
        top.addWidget(self.summary)
        self.cover_button = icon_button("picture", "Найти обложки в интернете", lambda: self.find_covers(force=True))
        top.addWidget(self.cover_button)
        top.addWidget(icon_button("refresh", "Обновить", self.shown))
        top.addWidget(icon_button("folder", "Открыть папку загрузок", lambda: ctx.open_path(ctx.settings["folder"])))
        self.outer.addLayout(top)
        self.grid = QListWidget()
        self.grid.setObjectName("Posters")
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setIconSize(self.TILE)
        self.grid.setGridSize(QSize(self.TILE.width() + 22, self.TILE.height() + 62))
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setWordWrap(True)
        self.grid.setSpacing(6)
        self.grid.setUniformItemSizes(True)
        self.grid.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.grid.verticalScrollBar().setSingleStep(24)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.menu)
        self.grid.itemDoubleClicked.connect(self.watch)
        self.outer.addWidget(self.grid, 1)
        self.empty = label("Здесь будут обложки всего, что скачано. Пока пусто.", "Empty", wrap=True)
        self.outer.addWidget(self.empty)
        self.titles = []
        self.items = {}
        self.thumb_queue = []
        self.thumb_task = None
        self.cover_task = None
        self.scanning = False
        self.rescan = False
        self.synced = set()
        self.cover_queue = []
        self.cover_timer = QTimer(self)
        self.cover_timer.setInterval(0)
        self.cover_timer.timeout.connect(self.load_some_covers)
        self.scanned.connect(self.on_scanned)
        self.signature = None
        THUMBS.mkdir(parents=True, exist_ok=True)

    scanned = Signal(object)

    def shown(self):
        """Scan the folder in a helper thread; the old posters stay on screen meanwhile."""
        if self.scanning:
            self.rescan = True
            return
        self.scanning = True
        if not self.titles:
            self.summary.setText("Читаю папку…")
        folder = self.ctx.settings["folder"]
        threading.Thread(target=lambda: self.scanned.emit(library.scan(folder)), daemon=True).start()

    def on_scanned(self, titles):
        self.scanning = False
        if self.rescan:
            self.rescan = False
            self.shown()
        signature = [(t.name, t.size, len(t.files), str(t.cover)) for t in titles]
        if signature == self.signature:
            return                # nothing changed on disk: keep the wall as it is (no flicker)
        self.signature = signature
        self.titles = titles
        # Keep Explorer in step: every folder with a cover also gets it as its icon (in the background).
        folders = [(t.path, t.cover) for t in self.titles
                   if t.cover is not None and (str(t.path), str(t.cover)) not in self.synced and t.path.is_dir()]
        if folders:
            self.synced.update((str(p), str(c)) for p, c in folders)

            def sync(pairs=folders):
                from ..engines.foldericon import set_folder_poster
                for folder, cover in pairs:
                    set_folder_poster(folder, cover)
            threading.Thread(target=sync, daemon=True).start()
        total = sum(title.size for title in self.titles)
        self.summary.setText(f"{len(self.titles)} шт., {library.human_size(total)}" if self.titles else "")
        self.render()

    def on_sort(self):
        self.ctx.settings["library_sort"] = self.sort.currentData()
        self.render()

    def sorted_titles(self):
        key = self.sort.currentData()
        if key == "name":
            return sorted(self.titles, key=lambda t: t.name.lower())
        if key == "size":
            return sorted(self.titles, key=lambda t: t.size, reverse=True)
        return list(self.titles)

    def render(self):
        """Items appear at once with a placeholder; real covers are decoded a few at a time."""
        self.grid.setUpdatesEnabled(False)
        self.grid.clear()
        self.items.clear()
        self.thumb_queue.clear()
        self.cover_queue.clear()
        titles = self.sorted_titles()[:1500]
        for title in titles:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, title)
            self.describe(item)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            cover = title.cover or self.cached_thumb(title)
            cached = cached_poster(cover, title.name, self.TILE) if cover else None
            self.set_icon(item, cached or placeholder_icon(title.name, self.TILE))
            if cover is not None and cached is None:
                self.cover_queue.append((item, cover, title.name))
            if cover is None and title.kind != "audio":
                self.thumb_queue.append(title)
            self.grid.addItem(item)
            self.items[str(title.path)] = item
        self.grid.setUpdatesEnabled(True)
        self.apply_filter()
        if self.cover_queue:
            self.cover_timer.start()
        self.next_thumb()
        self.find_covers()

    KINDS = {"series": "сериал", "film": "фильм", "audio": "звук"}

    def describe(self, item):
        """Tile caption with the watched state: «сериал, 10 файлов, просмотрено 4 из 10»."""
        title = item.data(Qt.ItemDataRole.UserRole)
        meta = self.KINDS[title.kind] + (f", {len(title.files)} файлов" if len(title.files) > 1 else "")
        seen = self.ctx.watched.count(title.files)
        if seen:
            meta = self.KINDS[title.kind] + (", просмотрено" if len(title.files) == 1 else f", просмотрено {seen} из {len(title.files)}")
        item.setText(f"{title.name}\n{meta}")
        base = item.data(BASE_ICON)
        if base is not None:
            item.setIcon(watched_icon(base, seen, len(title.files), self.TILE))
        action = "смотреть дальше" if title.kind == "series" else "открыть"
        item.setToolTip(f"{title.name}\n{meta}, {library.human_size(title.size)}\n"
                        f"Двойной щелчок — {action}, правый — действия")

    def set_icon(self, item, icon):
        """Every poster goes through here, so the watched mark survives late-loading covers."""
        item.setData(BASE_ICON, icon)
        title = item.data(Qt.ItemDataRole.UserRole)
        item.setIcon(watched_icon(icon, self.ctx.watched.count(title.files), len(title.files), self.TILE))

    def watch(self, item):
        self.ctx.play_next(item.data(Qt.ItemDataRole.UserRole).files)
        self.describe(item)

    def mark(self, item, paths, watched):
        self.ctx.watched.set(paths, watched)
        self.describe(item)

    def load_some_covers(self):
        for _ in range(6):
            if not self.cover_queue:
                self.cover_timer.stop()
                return
            item, path, name = self.cover_queue.pop(0)
            self.set_icon(item, poster_icon(path, name, self.TILE))

    def apply_filter(self):
        """Filtering hides items instead of rebuilding the wall: instant even with hundreds of titles."""
        query = self.filter.text().strip().lower()
        shown = 0
        for index in range(self.grid.count()):
            item = self.grid.item(index)
            visible = not query or query in item.data(Qt.ItemDataRole.UserRole).name.lower()
            item.setHidden(not visible)
            shown += visible
        self.empty.setVisible(not shown)
        self.grid.setVisible(bool(shown))
        if self.titles and not shown:
            self.empty.setText("Ничего не нашлось.")
        elif not self.titles:
            self.empty.setText("Здесь будут обложки всего, что скачано. Пока пусто.")

    def find_covers(self, force=False):
        """Look up posters online for titles that have none; each title is tried once unless forced."""
        if self.cover_task is not None:
            return
        tried = set(self.ctx.settings.get("cover_tried", []))
        missing = [t for t in self.titles if t.cover is None and t.kind != "audio"
                   and (force or str(t.path) not in tried)][:40]
        if not missing:
            if force:
                self.ctx.status("У всех уже есть обложки")
            return
        # Loose files get their own folder (when a poster is found) so Explorer can show the cover too.
        items = [dict(name=t.name, path=str(t.path), folder=t.path.is_dir(), series=t.kind == "series",
                      tidy=self.ctx.settings.get("tidy_files", True)) for t in missing]
        self.ctx.settings["cover_tried"] = list(tried | {str(t.path) for t in missing})[-2000:]
        self.ctx.settings.save()
        self.cover_task = OneShot(worker_command("covers") + [json.dumps(items, ensure_ascii=False)], None, self)
        self.cover_task.line.connect(self.on_cover_line)
        self.cover_task.finished.connect(self.covers_done)
        self.ctx.status(f"Ищу обложки: {len(missing)}")
        self.cover_task.start()

    def on_cover_line(self, line):
        if not line.startswith("@@cover "):
            self.ctx.log(line + "\n")
            return
        image = Path(line[len("@@cover "):].strip())
        for key, item in self.items.items():
            base = Path(key)
            if image.parent == base or image.with_suffix("") == base.with_suffix(""):
                title = item.data(Qt.ItemDataRole.UserRole)
                self.set_icon(item, poster_icon(image, title.name, self.TILE))
                break

    def covers_done(self, _code):
        self.cover_task = None
        self.ctx.status("Поиск обложек закончен")
        self.signature = None
        self.shown()          # films may have moved into their own folders — rescan

    @staticmethod
    def thumb_path(title):
        key = hashlib.sha1(str(title.files[0]).encode("utf-8")).hexdigest()[:16]
        return THUMBS / f"{key}.jpg"

    def cached_thumb(self, title):
        path = self.thumb_path(title)
        return path if path.is_file() else None

    def next_thumb(self, retry=None):
        if self.thumb_task is not None or not self.ctx.ffmpeg:
            return
        if retry is None:
            if not self.thumb_queue:
                return
            title, seek = self.thumb_queue.pop(0), "120"
        else:
            title, seek = retry, "3"
        source = title.files[len(title.files) // 3]
        target = self.thumb_path(title)
        width, height = self.TILE.width() * 2, self.TILE.height() * 2
        command = [self.ctx.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", seek, "-i", str(source),
                   "-frames:v", "1", "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                   f"crop={width}:{height}", "-q:v", "4", str(target)]
        self.thumb_task = OneShot(command, None, self)
        self.thumb_task.finished.connect(lambda _code, t=title, s=seek: self.thumb_done(t, s))
        self.thumb_task.start()

    def thumb_done(self, title, seek):
        self.thumb_task = None
        path = self.thumb_path(title)
        item = self.items.get(str(title.path))
        if path.is_file() and path.stat().st_size:
            if item is not None:
                self.set_icon(item, poster_icon(path, title.name, self.TILE))
            self.next_thumb()
        elif seek != "3":
            self.next_thumb(retry=title)      # short video: take a frame near the start
        else:
            self.next_thumb()

    def menu(self, point):
        item = self.grid.itemAt(point)
        if item is None:
            return
        title = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        watched = self.ctx.watched
        following = watched.next_unwatched(title.files)
        if len(title.files) > 1:
            if following is not None:
                menu.addAction(f"Смотреть дальше: {following.stem}", lambda: self.watch(item))
            episodes = menu.addMenu("Серии (отметка — просмотрено)")
            for path in title.files[:300]:
                action = episodes.addAction(path.stem)
                action.setCheckable(True)
                action.setChecked(watched.is_watched(path))
                action.toggled.connect(lambda on, p=path: self.mark(item, [p], on))
        else:
            menu.addAction("Открыть", lambda: self.watch(item))
        if watched.count(title.files) < len(title.files):
            menu.addAction("Отметить всё просмотренным", lambda: self.mark(item, title.files, True))
        if watched.count(title.files):
            menu.addAction("Снять отметки «просмотрено»", lambda: self.mark(item, title.files, False))
        menu.addSeparator()
        menu.addAction("Показать в папке", lambda: self.ctx.reveal(title.files[0]))
        menu.addAction("Конвертировать…", lambda: self.ctx.convert_files(title.files))
        menu.addSeparator()
        if title.cover is not None:
            menu.addAction("Неверная обложка — убрать", lambda: self.remove_cover(title))
        menu.addAction("Удалить в корзину", lambda: self.delete(title))
        menu.exec(self.grid.viewport().mapToGlobal(point))

    def remove_cover(self, title):
        folder = title.path if title.path.is_dir() else None
        files = [title.cover] + ([*folder.glob("folder*.ico"), folder / "desktop.ini"] if folder else [])
        for path in files:
            try:
                if path and path.exists():
                    subprocess.run(["attrib", "-h", "-s", "-r", str(path)], capture_output=True,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    path.unlink()
            except OSError:
                pass
        if folder:
            subprocess.run(["attrib", "-r", str(folder)], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.ctx.status(f"Обложка убрана: {title.name}")
        self.signature = None
        self.shown()

    def delete(self, title):
        if QMessageBox.question(self, "Библиотека", f"Удалить «{title.name}» в корзину?"
                                ) != QMessageBox.StandardButton.Yes:
            return
        ok = QFile.moveToTrash(str(title.path))
        if isinstance(ok, tuple):
            ok = ok[0]
        if not ok:
            QMessageBox.warning(self, "Библиотека", "Не удалось переместить в корзину. Файл может быть открыт.")
        self.shown()


_POSTERS = {}            # (path, mtime) -> QIcon; covers are decoded once per session
_WATCHED = {}            # (base icon key, seen, total) -> QIcon with the watched mark
BASE_ICON = Qt.ItemDataRole.UserRole + 1


def watched_icon(icon, seen, total, size):
    """Poster with the watched state: a progress line for a series, dimmed with a check when all seen."""
    if not seen or not total:
        return icon
    key = (icon.cacheKey(), seen, total)
    cached = _WATCHED.get(key)
    if cached is not None:
        return cached
    width, height = size.width() * 2, size.height() * 2
    canvas = QPixmap(width, height)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawPixmap(0, 0, icon.pixmap(QSize(width, height)).scaled(
        width, height, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), 12, 12)
    painter.setClipPath(clip)
    if seen >= total:
        painter.fillRect(canvas.rect(), QColor(23, 19, 13, 120))
        radius = 26
        center_x, center_y = width - radius - 14, radius + 14
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.SCREEN))
        painter.drawEllipse(center_x - radius, center_y - radius, radius * 2, radius * 2)
        mark = QPainterPath()
        mark.moveTo(center_x - 11, center_y + 1)
        mark.lineTo(center_x - 3, center_y + 9)
        mark.lineTo(center_x + 12, center_y - 8)
        painter.setPen(QPen(QColor(theme.LAMP_INK), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(mark)
    else:
        bar = 10
        painter.fillRect(QRectF(0, height - bar, width, bar), QColor(23, 19, 13, 200))
        painter.fillRect(QRectF(0, height - bar, width * seen / total, bar), QColor(theme.LAMP))
    painter.end()
    result = _WATCHED[key] = QIcon(canvas)
    return result
_PLACEHOLDERS = {}


def _poster_key(path):
    try:
        return str(path), Path(path).stat().st_mtime
    except OSError:
        return str(path), 0


def cached_poster(path, name, size):
    return _POSTERS.get(_poster_key(path))


def poster_icon(path, name, size):
    key = _poster_key(path)
    icon = _POSTERS.get(key)
    if icon is None:
        icon = _POSTERS[key] = QIcon(poster_pixmap(path, name, size))
    return icon


def placeholder_icon(name, size):
    letter = (name[:1] or "?").upper()
    icon = _PLACEHOLDERS.get(letter)
    if icon is None:
        icon = _PLACEHOLDERS[letter] = QIcon(poster_pixmap(None, letter, size))
    return icon


def poster_pixmap(path, name, size):
    """Cover cropped to 2:3 with rounded corners; without one — a film-frame placeholder with the initial."""
    ratio = 2
    width, height = size.width() * ratio, size.height() * ratio
    canvas = QPixmap(width, height)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), 12, 12)
    painter.setClipPath(clip)
    image = QPixmap()
    if path:
        # Decode the poster straight at tile size: a 2000px JPEG costs a fraction of a full decode.
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        source = reader.size()
        if source.isValid() and source.width() > 0 and source.height() > 0:
            scale = max(width / source.width(), height / source.height())
            if scale < 1:
                reader.setScaledSize(QSize(max(1, round(source.width() * scale)),
                                           max(1, round(source.height() * scale))))
        image = QPixmap.fromImage(reader.read())
    if not image.isNull():
        scaled = image.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                              Qt.TransformationMode.SmoothTransformation)
        painter.drawPixmap(-(scaled.width() - width) // 2, 0 if scaled.height() > height * 1.2 else
                           -(scaled.height() - height) // 2, scaled)
    else:
        painter.fillRect(0, 0, width, height, QColor(theme.FILM))
        hole = QColor(theme.HALL)
        for y in range(16, height - 10, 30):
            painter.fillRect(QRectF(10, y, 12, 16), hole)
            painter.fillRect(QRectF(width - 22, y, 12, 16), hole)
        painter.setPen(QColor(theme.LAMP))
        font = QFont(theme.DISPLAY_FAMILY)
        font.setPixelSize(int(height * 0.32))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(QRectF(0, 0, width, height), Qt.AlignmentFlag.AlignCenter, (name[:1] or "?").upper())
    painter.end()
    canvas.setDevicePixelRatio(ratio)
    return canvas


# ------------------------------------------------------------------- converter
class ConverterPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Конвертер", "Сжать для телефона, вытащить звук или перепаковать в MP4. "
                                           "Новый файл появляется рядом с исходным.")
        self.preset = Segmented([(key, value["title"]) for key, value in converter.PRESETS.items()],
                                ctx.settings.get("convert_preset", "phone"))
        self.preset.changed.connect(self.on_preset)
        self.outer.addWidget(self.preset)
        self.preset_hint = label("", "Hint")
        self.outer.addWidget(self.preset_hint)
        top = QHBoxLayout()
        top.addWidget(button("Добавить файлы", self.pick))
        top.addWidget(button("Очистить", self.clear_files, "Quiet"))
        top.addStretch(1)
        self.start_button = button("Конвертировать", self.start, "Primary")
        top.addWidget(self.start_button)
        self.outer.addLayout(top)
        self.list = QListWidget()
        self.list.setAcceptDrops(True)
        self.setAcceptDrops(True)
        self.outer.addWidget(self.list, 1)
        self.progress = FilmStrip(inset=8)
        self.progress.hide()
        self.outer.addWidget(self.progress)
        self.state = label("Перетащи файлы сюда или нажми «Добавить файлы».", "Hint")
        self.outer.addWidget(self.state)
        self.files = []
        self.task = None
        self.on_preset(self.preset.value())

    def on_preset(self, value):
        self.ctx.settings["convert_preset"] = value
        self.preset_hint.setText(converter.PRESETS[value]["hint"])

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add([url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()])

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Файлы для конвертации", self.ctx.settings["folder"],
                                                "Видео и звук (*.mp4 *.mkv *.webm *.avi *.mov *.ts *.m4v *.mp3 *.m4a *.flac *.wav);;Все файлы (*)")
        self.add(files)

    def add(self, paths):
        for path in paths:
            if path and path not in self.files and Path(path).is_file():
                self.files.append(path)
                self.list.addItem(Path(path).name)
        self.state.setText(f"Файлов: {len(self.files)}" if self.files else "Список пуст.")

    def clear_files(self):
        if self.task is None:
            self.files.clear()
            self.list.clear()
            self.state.setText("Список пуст.")

    def start(self):
        if self.task is not None:
            self.task.stop()
            return
        if not self.ctx.ffmpeg:
            QMessageBox.warning(self, "Конвертер", "Не найден ffmpeg. Установи его или пакет imageio-ffmpeg.")
            return
        if not self.files:
            self.pick()
            return
        self.queue = list(range(len(self.files)))
        self.start_button.setText("Остановить")
        self.next()

    def next(self):
        if not self.queue:
            self.task = None
            self.start_button.setText("Конвертировать")
            self.progress.hide()
            self.state.setText("Готово. Новые файлы лежат рядом с исходными.")
            self.ctx.status("Конвертация завершена")
            return
        index = self.queue.pop(0)
        source = self.files[index]
        preset = self.preset.value()
        self.current = index
        self.duration = None
        self.task = OneShot(converter.command(self.ctx.ffmpeg, source, preset), None, self)
        self.task.line.connect(self.on_line)
        self.task.finished.connect(self.on_done)
        self.show_progress(0)
        self.progress.show()
        self.state.setText(f"{Path(source).name}: начинаю…")
        self.task.start()

    def show_progress(self, share):
        self.progress.set_frames([(max(0.0, min(1.0, share * 24 - i)), "active") for i in range(24)])

    def on_line(self, line):
        duration = converter.parse_duration(line)
        if duration:
            self.duration = duration
            return
        position = converter.parse_position(line)
        if position is not None and self.duration:
            share = min(1.0, position / self.duration)
            self.show_progress(share)
            self.state.setText(f"{Path(self.files[self.current]).name}: {share * 100:.0f}%")
        elif "Error" in line or "Invalid" in line:
            self.ctx.log(line + "\n")

    def on_done(self, code):
        item = self.list.item(self.current)
        if item:
            item.setText(Path(self.files[self.current]).name + (", готово" if code == 0 else ", не получилось"))
        if code != 0:
            self.ctx.log(f"Конвертация не удалась: {self.files[self.current]} (код {code})\n")
            if self.start_button.text() == "Остановить" and code in (1, -1) and not self.queue:
                pass
        self.next()


# -------------------------------------------------------------------- settings
class SettingsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Настройки", None)
        s = ctx.settings
        # The blocks live in a scroll area so nothing is cut off in a small window.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QWidget()
        page_layout = self.outer
        self.outer = QVBoxLayout(holder)
        self.outer.setContentsMargins(0, 0, 8, 0)
        self.outer.setSpacing(18)
        scroll.setWidget(holder)
        page_layout.addWidget(scroll, 1)

        def block(title, hint, widget):
            box = QVBoxLayout()
            box.setSpacing(6)
            box.addWidget(label(title, "Section"))
            if hint:
                box.addWidget(label(hint, "Hint", wrap=True))
            if isinstance(widget, QWidget):
                box.addWidget(widget)
            else:
                box.addLayout(widget)
            self.outer.addLayout(box)

        folder = QHBoxLayout()
        self.folder = QLineEdit(s["folder"])
        self.folder.editingFinished.connect(self.save_folder)
        folder.addWidget(self.folder, 1)
        folder.addWidget(button("Выбрать…", self.pick_folder))
        block("Папка для загрузок", None, folder)

        browser = Segmented([("background", "Скрыт"), ("minimized", "Свёрнут"), ("visible", "Окно")], s["browser"])
        browser.changed.connect(lambda value: self.put("browser", value))
        block("Браузер для сайтов", "Rezka и кинотеатры, которые прячут плеер. Если сайт просит проверку, "
              "выбери «Окно» и пройди её один раз.", browser)

        jobs = Segmented([(1, "1"), (2, "2"), (3, "3")], int(s.get("max_jobs", 3)))
        jobs.changed.connect(lambda value: (self.put("max_jobs", value), ctx.jobs.fill()))
        block("Сколько загрузок одновременно", "Остальные ждут в очереди и стартуют сами.", jobs)

        episodes = Segmented([(1, "По одной"), (3, "До трёх сразу")], int(s.get("episode_workers", 1)))
        episodes.changed.connect(lambda value: self.put("episode_workers", value))
        block("Серии внутри сезона", "Сколько серий одного сериала качать параллельно.", episodes)

        subtitles = QCheckBox("Встраивать субтитры в видео")
        subtitles.setChecked(bool(s.get("embed_subtitles", True)))
        subtitles.toggled.connect(lambda value: self.put("embed_subtitles", value))
        block("Субтитры", "Дорожки внутри файла, в папке остаётся только видео. Выключи, чтобы хранить их "
                          "рядом отдельными .srt.", subtitles)

        updates = QHBoxLayout()
        self.update_button = button("Проверить обновления", self.on_update_button, "Primary")
        updates.addWidget(self.update_button)
        self.update_label = label(f"Установлена {VERSION}", "Hint")
        updates.addWidget(self.update_label, 1)
        auto = QCheckBox("Проверять при запуске")
        auto.setChecked(bool(s.get("auto_update", True)))
        auto.toggled.connect(lambda value: self.put("auto_update", value))
        updates.addWidget(auto)
        block("Обновления", "Новая версия скачивается и ставится сама, загрузки и настройки сохраняются.", updates)

        tools = QHBoxLayout()
        tools.addWidget(button("Упаковать скачанное", ctx.tidy_downloads))
        tools.addWidget(button("Установить Chromium", ctx.install_chromium))
        tools.addStretch(1)
        block("Обслуживание", "«Упаковать скачанное» встроит лежащие рядом .srt в видео и спрячет иконки и "
                                "постеры во всей папке загрузок. Для сайтов Perfora открывает Google Chrome со "
                                "своим профилем, без Chrome — Edge. Chromium нужен, только если нет ни того, "
                                "ни другого.", tools)
        self.outer.addStretch(1)
        self.outer.addWidget(label(f"Perfora {VERSION}. Ctrl+Enter — скачать, Ctrl+1…8 — разделы.",
                                   "Hint"))

    def on_update_button(self):
        if self.ctx.update_info is not None:
            self.ctx.start_update()
        else:
            self.ctx.check_update()

    def update_text(self, text, info):
        self.update_label.setText(text)
        self.update_button.setText(f"Обновить до {info['version']}" if info else "Проверить обновления")
        self.update_button.setEnabled(not self.ctx.update_busy)

    def put(self, key, value):
        self.ctx.settings[key] = value
        self.ctx.settings.save()

    def save_folder(self):
        self.put("folder", self.folder.text().strip())

    def pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Папка для загрузок", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))
            self.save_folder()


# ------------------------------------------------------------------------- log
class LogPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Журнал", "Подробности всех загрузок, проверок и ошибок.")
        tools = QHBoxLayout()
        tools.addStretch(1)
        tools.addWidget(button("Очистить", lambda: self.text.clear(), "Quiet"))
        tools.addWidget(button("Копировать", self.copy))
        self.outer.addLayout(tools)
        self.text = QPlainTextEdit()
        self.text.setObjectName("Log")
        self.text.setReadOnly(True)
        self.text.setPlaceholderText("Пока пусто. Здесь появится ход загрузок и ошибки, если что-то пойдёт не так.")
        self.text.setMaximumBlockCount(4000)
        self.outer.addWidget(self.text, 1)
        self._buffer = []
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.flush)

    def write(self, value):
        self._buffer.append(value)
        if not self._timer.isActive():
            self._timer.start()           # no idle ticking: the timer runs only when there is text

    def flush(self):
        if not self._buffer:
            return
        text = "".join(self._buffer)
        self._buffer.clear()
        bar = self.text.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 4      # reading older lines? then don't yank the view
        cursor = QTextCursor(self.text.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        if follow:
            bar.setValue(bar.maximum())

    def copy(self):
        QGuiApplication.clipboard().setText(self.text.toPlainText())
        self.ctx.status("Журнал скопирован")
