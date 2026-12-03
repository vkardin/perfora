import json

from ..workers import DATA_DIR

DEFAULTS = {
    "folder": r"D:\Download\Films",
    "browser": "background",       # background | minimized | visible
    "episode_workers": 1,
    "max_jobs": 3,
    "quality": "1080",
    "history": [],
    "subscriptions": [],
    "check_hours": 6,
    "unfinished": [],
    "convert_preset": "phone",
    "embed_subtitles": True,
}


class Settings(dict):
    path = DATA_DIR / "settings.json"

    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                self.update(saved)
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self, ensure_ascii=False, indent=1), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass

    def remember_url(self, url):
        history = [url, *(item for item in self.get("history", []) if item != url)]
        self["history"] = history[:20]
        self.save()
