"""What has already been downloaded, grouped the way it lies in the folder."""
import os
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

VIDEO = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".ts", ".flv"}
AUDIO = {".mp3", ".m4a", ".opus", ".ogg", ".flac", ".wav", ".aac"}
PARTIAL = {".part", ".ytdl", ".tmp"}


@dataclass
class Title:
    name: str
    path: Path
    files: list = field(default_factory=list)
    size: int = 0
    modified: float = 0.0
    partial: int = 0

    @cached_property
    def cover(self):
        """A poster saved by the engines, or any image the user put next to the files."""
        candidates = []
        if self.path.is_dir():
            candidates += [self.path / name for name in ("poster.jpg", "cover.jpg", "folder.jpg", "poster.png")]
        else:
            candidates += [self.path.with_suffix(ext) for ext in (".jpg", ".png", ".webp")]
        return next((c for c in candidates if c.is_file()), None)

    @property
    def kind(self):
        audio = sum(1 for f in self.files if f.suffix.lower() in AUDIO)
        if audio and audio == len(self.files):
            return "audio"
        return "series" if len(self.files) > 1 else "film"


def human_size(size):
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if size < 1024 or unit == "ТБ":
            return f"{size:.0f} {unit}" if unit in ("Б", "КБ") else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def scan(folder):
    root = Path(folder)
    titles = {}
    if not root.is_dir():
        return []
    wanted = VIDEO | AUDIO | PARTIAL
    for directory, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if not name.startswith(".")]   # hidden download parts
        depth = len(Path(directory).relative_to(root).parts)
        if depth >= 3:
            dirs[:] = []         # deeper folders are never shown: do not even walk them
        if depth > 3:
            continue
        for name in names:
            suffix = os.path.splitext(name)[1].lower()
            if suffix not in wanted:
                continue
            path = Path(directory) / name
            relative = path.relative_to(root)
            group = relative.parts[0] if len(relative.parts) > 1 else path.stem
            base = root / relative.parts[0] if len(relative.parts) > 1 else path
            title = titles.setdefault(group, Title(group, base))
            try:
                stat = path.stat()
            except OSError:
                continue
            if suffix in PARTIAL:
                title.partial += 1
                continue
            title.files.append(path)
            title.size += stat.st_size
            title.modified = max(title.modified, stat.st_mtime)
    result = [title for title in titles.values() if title.files]
    for title in result:
        title.files.sort()
        title.cover          # look the poster up here (often in a helper thread), not while painting
    result.sort(key=lambda title: title.modified, reverse=True)
    return result
