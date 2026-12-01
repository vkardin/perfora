"""What was ever downloaded and what was watched.

Both survive deleting the files: the history keeps the link and options to download again,
the watched marks are keyed by the path inside the downloads folder, so a re-downloaded
episode comes back already marked.
"""
import json
import time
from pathlib import Path

from ..workers import DATA_DIR

HISTORY_FILE = DATA_DIR / "history.json"
WATCHED_FILE = DATA_DIR / "watched.json"
LIMIT = 1000


def _load(path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _save(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        pass


def voice_id(voice):
    return str(voice or "").split(" — ", 1)[0].strip()


class History:
    def __init__(self):
        self.items = _load(HISTORY_FILE, [])

    def save(self):
        _save(HISTORY_FILE, self.items[:LIMIT])

    @staticmethod
    def key_of(job):
        meta = job.meta or {}
        return "|".join((job.url, str(meta.get("season", "")), voice_id(meta.get("voice", "")),
                         "audio" if meta.get("audio_only") else ""))

    def find(self, key):
        return next((item for item in self.items if item["key"] == key), None)

    def for_url(self, url):
        url = url.strip()
        return [item for item in self.items if item["url"] == url]

    def started(self, job):
        """A download began: put it on top (or move an older one there)."""
        if not job.url:
            return
        key = self.key_of(job)
        item = self.find(key)
        if item is None:
            item = dict(key=key, url=job.url, created=time.time(), count=0, paths=[])
        else:
            self.items.remove(item)
        meta = job.meta or {}
        item.update(title=item.get("final_title") or job.title, source=job.source, kind=job.kind,
                    season=meta.get("season"), voice=meta.get("voice", ""), quality=meta.get("quality", ""),
                    audio_only=bool(meta.get("audio_only")), folder=job.folder, job=job.to_dict(),
                    state="running", updated=time.time(), auto=bool(job.auto))
        self.items.insert(0, item)
        self.save()

    def finished(self, job):
        if not job.url:
            return
        item = self.find(self.key_of(job))
        if item is None:
            return
        if job.auto and not job.got_files and item.get("count"):
            item["state"] = "done"           # a subscription check that found nothing new
            self.save()
            return
        item["state"] = job.state
        item["updated"] = time.time()
        if job.title and job.title != job.label:
            item["title"] = item["final_title"] = job.title
        if job.state == "done":
            item["count"] = item.get("count", 0) + 1
            item["done_at"] = time.time()
        paths = list(dict.fromkeys([*job.paths, *item.get("paths", [])]))
        item["paths"] = paths[:300]
        self.save()

    def remove(self, item):
        if item in self.items:
            self.items.remove(item)
            self.save()

    def clear(self):
        self.items = []
        self.save()


class Watched:
    """Watched marks, keyed by the path inside the downloads folder (case-insensitive)."""

    def __init__(self, settings):
        self.settings = settings
        self.marks = _load(WATCHED_FILE, {})

    def key(self, path):
        path = Path(path)
        try:
            relative = path.resolve().relative_to(Path(self.settings["folder"]).resolve())
            return relative.as_posix().lower()
        except (OSError, ValueError):
            return path.as_posix().lower()

    def is_watched(self, path):
        return self.key(path) in self.marks

    def set(self, paths, watched=True):
        for path in paths:
            if watched:
                self.marks[self.key(path)] = time.time()
            else:
                self.marks.pop(self.key(path), None)
        _save(WATCHED_FILE, self.marks)

    def count(self, paths):
        return sum(1 for path in paths if self.is_watched(path))

    def next_unwatched(self, paths):
        return next((path for path in paths if not self.is_watched(path)), None)

    def under(self, folder):
        """How many marks lie inside a folder of the downloads folder — also for deleted files."""
        prefix = self.key(folder).rstrip("/") + "/"
        return sum(1 for key in self.marks if key.startswith(prefix))
