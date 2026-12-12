"""Catalogs of online-cinema players: voices → seasons → episodes, read without playing anything.

Thousands of cinema sites embed one of a handful of players. Most of them are built on Playerjs
(HDVB, Tortuga, Ashdi and many more): the page of the player holds `file: ...` with the whole
playlist, sometimes scrambled. This module finds the player of a page, unscrambles the playlist
and turns its tree into one catalog that the download code understands.

A page is read as plain HTML first. Pages that hide the player behind scripts (encrypted tabs,
web components) are opened by the browser engine, which hands back the player frames and the
playlists those players already unscrambled (see read_frames()).

Catalog (plain dicts, so it travels as JSON):
    {"title", "poster", "kind": "series" | "film", "player",
     "voices": [{"name", "seasons": {"1": {"1": episode, ...}, ...}}]}
    episode: {"title", "streams": [[height, url], ...], "subtitles": [[code, url], ...], "referer"}
A film keeps its single "episode" under season "0", episode "0".
"""
import base64
import html as htmllib
import json
import re
from urllib.parse import urljoin, urlsplit

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

IFRAME = re.compile(r"<iframe\b[^>]*>", re.IGNORECASE)
IFRAME_SRC = re.compile(r"""\b(?:data-src|data-lazy-src|data-url|src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
NOT_PLAYERS = ("t.me", "telegram.org", "youtube.com", "youtube-nocookie.com", "google.com", "facebook.com",
               "vk.com", "twitter.com", "x.com", "disqus.com", "googletagmanager.com", "doubleclick.net",
               "instagram.com", "tiktok.com", "googlesyndication.com")
TRAILER = re.compile(r"/vod/|/vid/|trailer|трейлер", re.IGNORECASE)
FILE_FIELD = re.compile(r"""(?<![\w$.])["']?file["']?\s*:\s*(?P<q>['"`])(?P<v>.*?)(?<!\\)(?P=q)""", re.DOTALL)
META = {
    "title": re.compile(r"""<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)""", re.IGNORECASE),
    "poster": re.compile(r"""<meta[^>]+property=["']og:image["'][^>]+content=["']([^"']+)""", re.IGNORECASE),
}
TITLE_TAG = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
H1_TAG = re.compile(r"<h1[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)

SEASON = re.compile(r"(?:сезон|season|сезони|series)\s*№?\s*(\d+)|(\d+)\s*(?:-?й\s*)?(?:сезон|season)|^s(\d+)$",
                    re.IGNORECASE)
EPISODE = re.compile(r"(?:серія|серия|серiя|епізод|эпизод|episode|\bep\.?)\s*№?\s*(\d+)|\bs\d+\s*e(\d+)\b|"
                     r"(\d+)\s*(?:-?я\s*)?(?:серія|серия|епізод|эпизод|episode)", re.IGNORECASE)
VOICE_PREFIX = re.compile(r"^\{([^}]*)\}")
SUBTITLE_TAIL = re.compile(r"\(subtitle:(.*?)\)\s*$", re.DOTALL)
QUALITY_ITEM = re.compile(r"\[(?P<label>[^\]]*)\](?P<url>[^,\[]+)")
SUBTITLE_ITEM = re.compile(r"\[([^\]]*)\]\s*((?:https?:)?//[^,\s\[]+)")
SUBTITLE_CODES = (("укр", "uk"), ("ukr", "uk"), ("ua", "uk"), ("рус", "ru"), ("rus", "ru"), ("ru", "ru"),
                  ("eng", "en"), ("англ", "en"), ("en", "en"), ("pol", "pl"), ("deu", "de"), ("ger", "de"),
                  ("fr", "fr"), ("spa", "es"), ("ita", "it"), ("jap", "ja"), ("япон", "ja"))
DEFAULT_VOICE = "Основна"


# ------------------------------------------------------------------ network
def session():
    import requests
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "uk,ru;q=0.9,en;q=0.8"})
    return s


def fetch(http, url, referer=None):
    response = http.get(url, headers={"Referer": referer} if referer else {}, timeout=25)
    response.raise_for_status()
    response.encoding = response.encoding or "utf-8"
    return response.text


# ------------------------------------------------------------------ pages
def page_meta(page_html, key):
    match = META[key].search(page_html)
    if match:
        text = htmllib.unescape(match[1]).strip()
        return tidy_title(text) if key == "title" else text
    if key == "title":
        for pattern in (H1_TAG, TITLE_TAG):
            match = pattern.search(page_html)
            if match:
                text = htmllib.unescape(re.sub(r"<[^>]+>|\s+", " ", match[1])).strip()
                if text:
                    return tidy_title(text)
    return ""


JUNK = re.compile(r"\s+(?:дивитися|дивитись|дивіться|смотреть|онлайн|online|watch|українською|на українській|"
                  r"в хорошій якості|в хорошем качестве|безкоштовно|бесплатно)\b.*$", re.IGNORECASE)


def tidy_title(text):
    """'Серіал «Страйк» 1-7 сезон українською онлайн' → 'Страйк';
    'Поліція вісімдесятих 2026 дивитися українською онлайн' → 'Поліція вісімдесятих'."""
    quoted = re.search(r"«([^»]{2,})»", text)
    if quoted:
        return quoted[1].strip()
    cut = JUNK.sub("", text).strip()
    if cut != text:
        cut = re.sub(r"\s*\(?(?:19|20)\d{2}\)?$", "", cut).strip() or cut
    return cut or text


def player_links(page_html, base):
    """Player frames of a page, lazy ones too (their link waits in data-src until a click)."""
    found = []
    for tag in IFRAME.findall(page_html):
        for link in IFRAME_SRC.findall(tag):
            link = htmllib.unescape(link.strip())
            if not link or link.startswith(("about:", "javascript:", "data:", "blob:")):
                continue
            link = urljoin(base, link)
            host = (urlsplit(link).hostname or "").lower()
            if not host or any(host == item or host.endswith("." + item) for item in NOT_PLAYERS):
                continue
            if link not in found:
                found.append(link)
    found.sort(key=lambda link: bool(TRAILER.search(link)))      # trailers last
    return found


# ------------------------------------------------------------------ unscrambling
def tortuga_decode(value):
    """Tortuga keeps its playlist as base64 XOR-ed with a key that starts at the first byte."""
    clean = re.sub(r"[^A-Za-z0-9+/]", "", value)
    if len(clean) < 8:
        return ""
    try:
        data = base64.b64decode(clean + "=" * ((4 - len(clean) % 4) % 4))
    except ValueError:
        return ""
    if len(data) < 2:
        return ""
    salt = data[0]
    return bytes(byte ^ ((salt + 7 * index + 13) % 256) for index, byte in enumerate(data[1:])).decode(
        "utf-8", "replace")


def looks_like_playlist(text):
    text = text.strip()
    return text.startswith(("[", "{", "http", "//")) or bool(re.match(r"^\[\d{3,4}p?\]", text))


def unscramble(value):
    value = value.replace("\\/", "/").replace("\\'", "'").replace('\\"', '"').strip()
    if looks_like_playlist(value):
        return value
    if value.startswith("#"):
        return ""            # Playerjs's own "#2…" encoding: the browser engine reads those
    decoded = tortuga_decode(value)
    return decoded if decoded and looks_like_playlist(decoded) else ""


def player_files(player_html):
    """Every playlist-looking `file:` value of a player page, unscrambled."""
    found = []
    for match in FILE_FIELD.finditer(player_html):
        value = unscramble(match["v"])
        if value and value not in found:
            found.append(value)
    return found


# ------------------------------------------------------------------ playlists → catalog
def number(pattern, text):
    match = pattern.search(text or "")
    if not match:
        return None
    return int(next(group for group in match.groups() if group))


def subtitle_code(label):
    low = label.lower()
    for key, code in SUBTITLE_CODES:
        if low.startswith(key) or key in low.split():
            return code
    return re.sub(r"[^\w-]", "", low)[:12] or "sub"


def parse_subtitles(raw):
    found = []
    for label, link in SUBTITLE_ITEM.findall(raw or ""):
        link = "https:" + link if link.startswith("//") else link
        code = subtitle_code(label)
        codes = [item[0] for item in found]
        if code in codes:
            code = f"{code}-{codes.count(code) + 1}"
        found.append([code, link])
    return found


def quality_variants(raw):
    """'[480p]url1,[1080p]url2 or url3' → [[1080, url2], [480, url1]]; a bare link → [[0, url]]."""
    raw = raw.strip()
    variants = []
    for match in QUALITY_ITEM.finditer(raw):
        digits = re.search(r"\d{3,4}", match["label"])
        height = int(digits[0]) if digits else (2160 if "4k" in match["label"].lower() else 0)
        link = match["url"].split(" or ")[0].strip()
        if link.startswith("//"):
            link = "https:" + link
        if link.startswith("http"):
            variants.append([height, link])
    if not variants:
        link = raw.split(" or ")[0].strip()
        if link.startswith("//"):
            link = "https:" + link
        if link.startswith("http"):
            variants.append([0, link])
    return sorted(variants, key=lambda item: -item[0])


def split_voices(raw):
    """'{Voice A}url;{Voice B}url' → [(voice or None, part)]."""
    parts = re.split(r"[;,](?=\{)", raw) if raw.startswith("{") else [raw]
    result = []
    for part in parts:
        match = VOICE_PREFIX.match(part.strip())
        result.append((match[1].strip() or None, part.strip()[match.end():]) if match else (None, part.strip()))
    return result


def leaves(items, path=()):
    """(titles of the folders above, item, season hint) for every playable item of a Playerjs tree."""
    for item in items:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"<[^>]+>", "", str(item.get("title") or item.get("comment") or "")).strip()
        if isinstance(item.get("folder"), list):
            hint = dict(title=title, season=item.get("season"))
            yield from leaves(item["folder"], path + (hint,))
        elif item.get("file"):
            yield path, item, title


def build_catalog(playlist, referer):
    """A Playerjs playlist (JSON text or a bare link list) → catalog dict, or None."""
    playlist = playlist.strip()
    if playlist.startswith("["):
        try:
            data = json.loads(playlist)
        except ValueError:
            data = None
        if not isinstance(data, list):
            data = [dict(file=playlist)]        # "[1080p]url,[720p]url": one quality list
    elif playlist.startswith("{"):
        try:
            data = json.loads(playlist)
            data = data if isinstance(data, list) else [data]
        except ValueError:
            data = [dict(file=playlist)]        # "{Voice}url;{Voice}url"
    else:
        data = [dict(file=playlist)]

    entries = []          # (voice, season, episode, title, raw file, subtitles)
    for path, item, title in leaves(data):
        season = None
        for folder in path:
            season = (int(folder["season"]) if str(folder.get("season") or "").isdecimal()
                      else number(SEASON, folder["title"])) or season
        if str(item.get("season") or "").isdecimal():
            season = int(item["season"])
        episode = number(EPISODE, title)
        if episode is None and str(item.get("number") or item.get("episode") or "").isdecimal() and (path or season):
            episode = int(item.get("number") or item.get("episode"))
        folder_voices = [folder["title"] for folder in path
                         if folder["title"] and number(SEASON, folder["title"]) is None
                         and number(EPISODE, folder["title"]) is None]
        raw = str(item["file"])
        subtitles = parse_subtitles(str(item.get("subtitle") or ""))
        for voice, part in split_voices(raw):
            tail = SUBTITLE_TAIL.search(part)
            own_subtitles = parse_subtitles(tail[1]) if tail else []
            part = part[:tail.start()] if tail else part
            name = voice or " / ".join(folder_voices) or None
            if name is None and season is None and episode is None and title:
                name = title                       # a film whose items are its voices
            entries.append((name, season, episode, title, part, own_subtitles or subtitles))
    if not entries:
        return None

    series = any(season is not None or episode is not None for _, season, episode, *_ in entries)
    voices = {}
    for name, season, episode, title, part, subtitles in entries:
        streams = quality_variants(part)
        if not streams:
            continue
        voice = voices.setdefault(name or DEFAULT_VOICE, {})
        if series:
            season_key = str(season or 1)
            episodes = voice.setdefault(season_key, {})
            episode_key = str(episode if episode is not None else len(episodes) + 1)
        else:
            season_key, episode_key = "0", "0"
            episodes = voice.setdefault(season_key, {})
            if episode_key in episodes:
                continue
        episodes[episode_key] = dict(title=title, streams=streams, subtitles=subtitles, referer=referer)
    voices = [dict(name=name, seasons=seasons) for name, seasons in voices.items() if seasons]
    if not voices:
        return None
    return dict(kind="series" if series else "film", voices=voices, player=referer)


def catalog_from_player(player_html, player_url):
    """The largest playlist a player page holds (the main one, not a trailer or an ad)."""
    best = None
    for playlist in player_files(player_html):
        catalog = build_catalog(playlist, player_url)
        if catalog and (best is None or size(catalog) > size(best)):
            best = catalog
    return best


def size(catalog):
    return sum(len(episodes) for voice in catalog["voices"] for episodes in voice["seasons"].values())


def finish(catalog, page_html, page_url):
    catalog["title"] = page_meta(page_html, "title") if page_html else ""
    poster = page_meta(page_html, "poster") if page_html else ""
    catalog["poster"] = urljoin(page_url, poster) if poster else ""
    catalog["page"] = page_url
    return catalog


def find(url, log=print):
    """Catalog of a page or a player link from plain HTML, or None (then the browser engine tries)."""
    http = session()
    page = fetch(http, url)
    own = catalog_from_player(page, url)
    if own:
        log(f"Плеер {urlsplit(url).hostname}: список серий прямо в его коде")
        return finish(own, page, url)
    for link in player_links(page, url)[:8]:
        try:
            player_html = fetch(http, link, referer=url)
        except Exception:  # noqa: BLE001 — a dead or blocked frame: try the next one
            continue
        catalog = catalog_from_player(player_html, link)
        if catalog:
            log(f"Плеер {urlsplit(link).hostname}: список серий прямо в его коде, браузер не нужен")
            return finish(catalog, page, url)
    return None


def merge(catalogs):
    """Several players on one page (tabs with other voices) → one catalog with all their voices."""
    catalogs = [item for item in catalogs if item]
    if not catalogs:
        return None
    main = max(catalogs, key=size)
    seen = {voice["name"] for voice in main["voices"]}
    for other in catalogs:
        if other is main or other["kind"] != main["kind"]:
            continue
        for voice in other["voices"]:
            name = voice["name"]
            if name in seen:
                if name == DEFAULT_VOICE:
                    name = urlsplit(other["player"]).hostname or name
                else:
                    continue
            seen.add(name)
            main["voices"].append(dict(voice, name=name))
    return main


# ------------------------------------------------------------------ choosing
def voice_lines(catalog, season=None):
    """'  1 — Name (12 серий)' lines for the check, numbered in catalog order."""
    lines = []
    for index, voice in enumerate(catalog["voices"], 1):
        if catalog["kind"] == "film":
            lines.append(f"  {index} — {voice['name']}")
            continue
        seasons = voice["seasons"]
        if season is not None and str(season) in seasons:
            count = len(seasons[str(season)])
            lines.append(f"  {index} — {voice['name']} ({count} {plural(count, 'серия', 'серии', 'серий')})")
        else:
            numbers = sorted(int(key) for key in seasons)
            span = (f"сезон {numbers[0]}" if len(numbers) == 1 else f"сезоны {numbers[0]}–{numbers[-1]}")
            lines.append(f"  {index} — {voice['name']} ({span})")
    return lines


def plural(count, one, few, many):
    if count % 10 == 1 and count % 100 != 11:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many


def pick_voice(catalog, wanted):
    """'2 — Name' / '2' / 'Name' → the voice; matched by name first, so a subscription survives
    a site that reorders its voices. Empty → the first voice."""
    voices = catalog["voices"]
    wanted = (wanted or "").strip()
    if not wanted:
        return voices[0]
    number_part, _, name_part = wanted.partition(" — ")
    name_part = re.sub(r"\s*\([^)]*\)\s*$", "", name_part).strip()
    for voice in voices:
        if name_part and voice["name"].lower() == name_part.lower():
            return voice
        if not name_part and voice["name"].lower() == wanted.lower():
            return voice
    if number_part.strip().isdecimal() and 1 <= int(number_part) <= len(voices):
        return voices[int(number_part) - 1]
    return None


def pick_stream(streams, quality):
    """Best variant not above the chosen height (a single master playlist is left to yt-dlp)."""
    limit = int(quality) if str(quality).isdecimal() else 10 ** 6
    fitting = [item for item in streams if item[0] <= limit]
    return (fitting[0] if fitting else streams[-1])[1]


def summary(catalog):
    """Short JSON for the app: what to show in the season / voice fields."""
    seasons = sorted({int(key) for voice in catalog["voices"] for key in voice["seasons"]})
    counts = {}
    for voice in catalog["voices"]:
        for key, episodes in voice["seasons"].items():
            counts[key] = max(counts.get(key, 0), len(episodes))
    return dict(title=catalog.get("title") or "", kind=catalog["kind"], seasons=seasons, episodes=counts,
                voices=[voice["name"] for voice in catalog["voices"]], player=urlsplit(catalog["player"]).hostname,
                poster=catalog.get("poster") or "")
