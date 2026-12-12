"""Download sources. Add a new site by writing one more Source subclass and listing it in SOURCES."""
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from ..workers import worker_command

REZKA_HOSTS = {"rezka.ag", "hdrezka.ag", "www.rezka.ag", "www.hdrezka.ag"}


@dataclass
class Request:
    """What the person asked for in the download bar."""
    url: str
    folder: str
    season: int = 1
    start: int = 1
    voice: str = ""
    quality: str = "1080"
    audio_only: bool = False
    browser: str = "background"
    episode_workers: int = 1
    embed_subtitles: bool = True
    extra: dict = field(default_factory=dict)


class Source:
    name = "base"
    title = "Источник"
    uses_browser = False
    options = ()            # which fields the download bar shows: season, start, voice, quality, audio

    def matches(self, url):
        return False

    def kind(self, url):
        return "video"

    def describe(self, url):
        return self.title

    def label(self, request):
        path = urlsplit(request.url).path.rstrip("/")
        slug = path.rsplit("/", 1)[-1] or urlsplit(request.url).hostname or request.url
        slug = re.sub(r"^\d+-", "", slug.removesuffix(".html")).replace("-", " ").replace("_", " ").strip()
        return (slug[:1].upper() + slug[1:]) if slug else request.url

    def download_command(self, request):
        raise NotImplementedError

    def check_command(self, request):
        return None

    def headless(self, request):
        return False


class RezkaSource(Source):
    name = "rezka"
    title = "Rezka"
    uses_browser = True
    options = ("season", "start", "voice", "quality")

    def matches(self, url):
        return (urlsplit(url).hostname or "") in REZKA_HOSTS

    def kind(self, url):
        return "film" if "/films/" in url else "series"

    def describe(self, url):
        return "Rezka, фильм" if self.kind(url) == "film" else "Rezka, сериал"

    def label(self, request):
        base = super().label(request)
        if self.kind(request.url) == "series":
            base += f", сезон {request.season}"
            if request.start > 1:
                base += f" с {request.start} серии"
        return base

    def _base(self, request):
        command = worker_command("rezka") + [request.url, str(request.season), "--browser",
                                             "--output", request.folder]
        if request.browser == "minimized":
            command.append("--minimized")
        return command

    def headless(self, request):
        return request.browser == "background"

    def check_command(self, request):
        return self._base(request) + ["--list"]

    def download_command(self, request):
        voice = request.voice.split(" — ", 1)[0].strip()
        if not voice.isdecimal():
            raise ValueError("Выбери озвучку: нажми «Проверить» и выбери её из списка.")
        return (self._base(request) + ["--voice", voice, "--quality", str(request.quality),
                                       "--start-episode", str(request.start),
                                       "--episode-workers", str(request.episode_workers)]
                + ([] if request.embed_subtitles else ["--keep-srt"]))


_EXTRACTOR_CACHE = {}
_EXTRACTOR_LOCK = threading.Lock()
_EXTRACTORS = None
KNOWN_SITES = ("youtube.com", "youtu.be", "vk.com", "vkvideo.ru", "twitch.tv", "soundcloud.com", "tiktok.com",
               "instagram.com", "x.com", "twitter.com", "rutube.ru", "vimeo.com", "dailymotion.com", "ok.ru",
               "bilibili.com", "reddit.com", "facebook.com", "coub.com")


def _extractor_key(url):
    parts = urlsplit(url)
    path = parts.path.split("/")
    return (parts.hostname or "").lower(), path[1] if len(path) > 1 else ""


def _known_site(url):
    host = (urlsplit(url).hostname or "").lower()
    return any(host == item or host.endswith("." + item) for item in KNOWN_SITES)


def extractor_known(url):
    """Cached answer of has_extractor() or None — never blocks, safe to call while the user types."""
    found = _EXTRACTOR_CACHE.get(_extractor_key(url))
    if found is None and _known_site(url):
        return True              # well-known video site: show it as such right away
    return found


def has_extractor(url):
    """True when yt-dlp has a dedicated extractor for this site (not just the generic one).

    The first call imports yt-dlp's ~1800 extractors (seconds), so the UI calls it off the main thread.
    """
    global _EXTRACTORS
    key = _extractor_key(url)
    if key in _EXTRACTOR_CACHE:
        return _EXTRACTOR_CACHE[key]
    with _EXTRACTOR_LOCK:
        if key in _EXTRACTOR_CACHE:
            return _EXTRACTOR_CACHE[key]
        try:
            if _EXTRACTORS is None:
                from yt_dlp.extractor import gen_extractor_classes
                _EXTRACTORS = [ie for ie in gen_extractor_classes() if ie.ie_key() != "Generic"]
            found = any(ie.suitable(url) for ie in _EXTRACTORS)
        except Exception:  # noqa: BLE001 — yt-dlp missing: rely on the list of well-known sites
            found = _known_site(url)
        _EXTRACTOR_CACHE[key] = found
    return found


DIRECT_FILE = re.compile(r"\.(mp4|m3u8|mkv|webm|mp3|m4a)(?:$|[?#])", re.IGNORECASE)


class YtDlpSource(Source):
    """Sites yt-dlp knows: YouTube, VK, Twitch, SoundCloud, TikTok and ~1800 more."""
    name = "ytdlp"
    title = "yt-dlp"
    options = ("start", "quality", "audio")

    def matches(self, url, wait=True):
        if urlsplit(url).scheme not in ("http", "https"):
            return False
        if DIRECT_FILE.search(urlsplit(url).path):
            return True          # a direct file or playlist link
        return has_extractor(url) if wait else extractor_known(url)

    def describe(self, url):
        host = (urlsplit(url).hostname or "").removeprefix("www.").removeprefix("m.")
        known = {"youtube.com": "YouTube", "youtu.be": "YouTube", "vk.com": "VK", "vkvideo.ru": "VK Видео",
                 "twitch.tv": "Twitch", "soundcloud.com": "SoundCloud", "tiktok.com": "TikTok",
                 "instagram.com": "Instagram", "x.com": "X", "twitter.com": "X", "rutube.ru": "Rutube"}
        return known.get(host, host or "Сайт")

    def label(self, request):
        parts = urlsplit(request.url)
        where = self.describe(request.url)
        if "list=" in parts.query or "/playlist" in parts.path:
            return f"Плейлист, {where}"
        if parts.path in ("/watch", "/", "") or len(super().label(request)) < 4:
            return f"Видео, {where}"
        return f"{super().label(request)}, {where}"

    def _base(self, request):
        return worker_command("ytdlp") + ["--ignore-config", "--newline", "--no-colors", "--windows-filenames",
                                          "--no-overwrites", "--continue", "-P", request.folder]

    def check_command(self, request):
        return self._base(request) + ["--flat-playlist", "--print", "%(playlist_index|)s — %(title)s", "--",
                                      request.url]

    def download_command(self, request):
        # Several fragments at once: HLS/DASH streams (YouTube, VK, Twitch…) arrive several times faster.
        command = self._base(request) + ["--concurrent-fragments", "4"]
        if request.audio_only:
            command += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
        else:
            height = str(request.quality).strip()
            if height.isdecimal():
                command += ["-f", f"bv*[height<={height}]+ba/b[height<={height}]/bv*+ba/b",
                            "--merge-output-format", "mp4"]
        archive = request.extra.get("archive")
        if archive:
            command += ["--download-archive", archive]
        if request.start > 1:
            command += ["-I", f"{request.start}:"]
        ffmpeg = request.extra.get("ffmpeg")
        if ffmpeg:
            command += ["--ffmpeg-location", ffmpeg]
        return command + ["--", request.url]


# What a check found out about a player page: "series" or "film". Until then a page counts as a film.
PLAYER_KINDS = {}


class BrowserSource(Source):
    """Any other site with a video player (online cinemas). engines/player.py reads the player's own
    playlist — every season and voice, no ads — and only falls back to catching the stream in Chromium."""
    name = "browser"
    title = "Плеер сайта"
    uses_browser = True
    options = ("season", "start", "voice", "quality")

    def matches(self, url):
        return urlsplit(url).scheme in ("http", "https")

    def kind(self, url):
        return PLAYER_KINDS.get(url.strip(), "film")

    def describe(self, url):
        host = (urlsplit(url).hostname or "сайт").removeprefix("www.")
        return f"{host}, плеер сайта"

    def label(self, request):
        base = super().label(request)
        if self.kind(request.url) == "series":
            base += f", сезон {request.season}"
            if request.start > 1:
                base += f" с {request.start} серии"
        return base

    def headless(self, request):
        return request.browser == "background"

    def _base(self, request):
        command = worker_command("player") + [request.url, "--output", request.folder,
                                              "--quality", str(request.quality)]
        if request.browser == "minimized":
            command.append("--minimized")
        if request.browser == "visible":
            command.append("--visible")
        return command

    def check_command(self, request):
        return self._base(request) + ["--list", "--season", str(request.season)]

    def download_command(self, request):
        command = self._base(request) + ["--season", str(request.season), "--start", str(request.start),
                                         "--episode-workers", str(request.episode_workers)]
        if request.voice.strip():
            command += ["--voice", request.voice.strip()]
        if request.extra.get("follow"):
            command.append("--follow")
        if not request.embed_subtitles:
            command.append("--keep-srt")
        return command


BrowserSource.instance = BrowserSource()
SOURCES = [RezkaSource(), YtDlpSource(), BrowserSource.instance]


def source_for(url):
    for source in SOURCES:
        if source.matches(url):
            return source
    return None


def source_for_now(url):
    """Like source_for(), but never waits for yt-dlp: returns (source, certain).

    certain=False means yt-dlp's site list is not loaded yet and the answer may change to yt-dlp.
    """
    for source in SOURCES:
        if isinstance(source, YtDlpSource):
            known = source.matches(url, wait=False)
            if known is None:
                return BrowserSource.instance if BrowserSource.instance.matches(url) else None, False
            if known:
                return source, True
            continue
        if source.matches(url):
            return source, True
    return None, True


def valid_folder(folder):
    path = Path(folder.strip())
    if not path.is_absolute():
        raise ValueError("Укажи полный путь к папке сохранения в настройках.")
    return str(path)
