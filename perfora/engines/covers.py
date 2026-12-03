"""Find posters for library titles that have none.

usage: covers <json list of {"name", "path", "folder": bool}>
Prints "@@cover <path to saved image>" for each poster found.
Sources (no keys needed): iTunes Search API, then Wikipedia (ru, en).
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

AGENT = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/124.0 Safari/537.36 Perfora/4.1", "Accept-Language": "ru,en;q=0.8"}


def get_json(url):
    """GET with polite retries: iTunes answers 403/429 when asked too often."""
    import time
    from urllib.error import HTTPError
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=AGENT), timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            if error.code in (403, 429, 503) and attempt < 2:
                time.sleep(4 * (attempt + 1))
                continue
            raise


def get_bytes(url):
    with urlopen(Request(url, headers=AGENT), timeout=20) as response:
        return response.read()


TAGS = re.compile(r"(?i)\b(\d{3,4}p|2160|4k|uhd|hdr|sdr|web-?dl|web-?rip|webrip|bdrip|bd-?remux|bluray|hdrip|dvdrip|"
                  r"hdtv|amzn|nf|ma|dsnp|hmax|atvp|x26[45]|h\.?26[45]|hevc|avc|aac|ac3|ddp?\d?|dts|lic|kp|"
                  r"rus?|eng|ukr|dub|mvo|avo|hardsub|sub|subs|proper|repack|extended|remastered|"
                  r"дубляж|многоголос\w*|субтитры|hdrezka\w*|s\d{1,2}(e\d{1,3})?|сезон \d+|season \d+)\b")


def clean(name):
    """'Good.Luck.Have.Fun.Dont.Die.2025.1080p.AMZN.WEB-DL' -> ('Good Luck Have Fun Dont Die', '2025')"""
    text = re.sub(r"\([^()]*(\([^()]*\))?[^()]*\)", lambda m: " " + m.group(0) + " ", name)
    year = re.search(r"(?<!\d)(19[2-9]\d|20[0-4]\d)(?!\d)", text)
    if year and year.start() > 2:
        text = text[:year.start()]                 # release names: everything after the year is tags
    text = re.sub(r"\([^()]*(\([^()]*\))?[^()]*\)|\[[^\]]*\]", " ", text)
    text = re.sub(r"[._]+", " ", text)
    tag = TAGS.search(text)
    if tag and tag.start() > 2:
        text = text[:tag.start()]
    text = re.sub(r"\s+", " ", text).strip(" -—,_:([")
    return text, (year[1] if year else None)


def norm(text):
    text = text.lower().replace("ё", "е")
    text = re.sub(r"['’`]", "", text)               # don't == dont
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^\w]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def same_title(query, found):
    from difflib import SequenceMatcher

    a, b = norm(query), norm(found)
    if not a or not b:
        return False
    if a == b or b.startswith(a + " ") or a.startswith(b + " "):
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.82


def year_ok(year, found):
    if not year or not found:
        return True
    try:
        return abs(int(str(found)[:4]) - int(year)) <= 1
    except ValueError:
        return True


def from_itunes(title, year, series):
    media, entity = ("tvShow", "tvSeason") if series else ("movie", "movie")
    for country in ("RU", "US", "UA"):
        data = get_json(f"https://itunes.apple.com/search?term={quote(title)}&media={media}&entity={entity}"
                        f"&limit=10&country={country}")
        for item in data.get("results", []):
            name = item.get("trackName") or item.get("collectionName") or ""
            if series:
                name = re.split(r",\s*(season|сезон)", name, flags=re.IGNORECASE)[0]
            if same_title(title, name) and year_ok(year, item.get("releaseDate")):
                art = item.get("artworkUrl100")
                if art:
                    return re.sub(r"/\d+x\d+bb\.", "/600x900bb.", art)
    return None


def from_imdb(title, year, series):
    """IMDb's public search suggestions: great for English titles, posters included."""
    slug = re.sub(r"[^\w]+", "_", title.lower()).strip("_")
    if not slug:
        return None
    data = get_json(f"https://v3.sg.media-imdb.com/suggestion/x/{quote(slug)}.json")
    wanted = ("tvSeries", "tvMiniSeries") if series else ("movie", "tvMovie", "video")
    for item in data.get("d", []):
        image = (item.get("i") or {}).get("imageUrl")
        if not image or item.get("qid") not in wanted + (("movie",) if series else ()):
            continue
        if same_title(title, item.get("l", "")) and year_ok(year, item.get("y")):
            return re.sub(r"\._V1_.*(\.\w+)$", r"._V1_SX600\1", image)
    return None


def from_wikipedia(title, year, series):
    kinds = ("фильм", "сериал", "мультфильм", "аниме", "film", "series", "animated", "miniseries")
    for lang, hint in (("ru", "телесериал" if series else "фильм"), ("en", "TV series" if series else "film")):
        query = f"{title} {year or ''} {hint}".strip()
        data = get_json(f"https://{lang}.wikipedia.org/w/api.php?action=query&format=json&generator=search"
                        f"&gsrlimit=5&gsrsearch={quote(query)}&prop=pageimages|description&piprop=original")
        pages = sorted((data.get("query", {}).get("pages", {}) or {}).values(), key=lambda p: p.get("index", 99))
        for page in pages:
            description = (page.get("description") or "").lower()
            original = page.get("original", {})
            if not original.get("source") or original.get("height", 0) <= original.get("width", 1):
                continue
            if not any(word in description or word in page.get("title", "").lower() for word in kinds):
                continue                                   # a person, a city, a book — not our poster
            if same_title(title, page.get("title", "")) and (not year or year in description + page.get("title", "")
                                                              or year_ok(year, None)):
                return original["source"]
    return None


class RezkaPosters:
    """Last resort, best for Russian titles: Rezka's own search (its posters cover nearly everything).
    One browser for the whole batch, opened only if needed."""

    def __init__(self):
        self.playwright = self.browser = self.page = None

    def find(self, title, year, series):
        if self.page is None:
            from playwright.sync_api import sync_playwright
            from perfora.engines.browser import launch
            import os
            self.playwright = sync_playwright().start()
            profile = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Kinoflow2" / "Chromium"
            self.browser = launch(self.playwright, profile, headless=True, args=["--mute-audio"])
            self.page = self.browser.pages[0] if self.browser.pages else self.browser.new_page()
        self.page.goto(f"https://rezka.ag/search/?do=search&subaction=search&q={quote(title)}",
                       wait_until="domcontentloaded", timeout=45000)
        self.page.locator(".b-content__inline_items, .b-info__message").first.wait_for(timeout=15000)
        items = self.page.evaluate("""() => [...document.querySelectorAll('.b-content__inline_item')].map(el => ({
            title: (el.querySelector('.b-content__inline_item-link a') || {}).textContent || '',
            info: (el.querySelector('.b-content__inline_item-link div') || {}).textContent || '',
            image: (el.querySelector('.b-content__inline_item-cover img') || {}).src || ''}))""")
        for item in items:
            if item["image"] and same_title(title, item["title"]) and (not year or year in item["info"]
                                                                       or year_ok(year, None)):
                return item["image"]
        return None

    def close(self):
        try:
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except Exception:  # noqa: BLE001
            pass


def main():
    items = json.loads(sys.argv[1])
    found = 0
    rezka = RezkaPosters()

    def from_rezka(title, year, series):
        return rezka.find(title, year, series)
    for item in items:
        title, year = clean(item["name"])
        if len(title) < 2:
            continue
        series = item.get("series", False)
        url = None
        cyrillic = bool(re.search(r"[а-яё]", title, re.IGNORECASE))
        finders = ((from_itunes, from_rezka, from_wikipedia, from_imdb) if cyrillic
                   else (from_imdb, from_itunes, from_wikipedia, from_rezka))
        for finder in finders:
            try:
                url = finder(title, year, series)
            except Exception as error:  # noqa: BLE001
                print(f"{title}: {finder.__name__[5:]} — {type(error).__name__} {getattr(error, 'code', '')} "
                      f"{str(error)[:80]}".rstrip(), flush=True)
            if url:
                break
        if not url:
            print(f"Обложка не найдена: {title}", flush=True)
            continue
        try:
            image = get_bytes(url)
            if len(image) < 2000:
                raise ValueError("слишком маленькая картинка")
        except Exception as error:  # noqa: BLE001
            print(f"{title}: не удалось скачать обложку ({type(error).__name__} {getattr(error, 'code', '')})",
                  flush=True)
            continue
        path = Path(item["path"])
        if not item.get("folder") and item.get("tidy") and path.is_file():
            folder = path.with_name(re.sub(r'[<>:"/\\|?*]', "_", title)[:90].strip(" .") or path.stem)
            try:
                folder.mkdir(exist_ok=True)
                moved = folder / path.name
                path.replace(moved)
                print(f"Перенёс в папку: {moved}", flush=True)
                path, item["folder"] = folder, True
            except OSError as error:
                print(f"{path.name}: не удалось перенести в папку ({error})", flush=True)
        target = path / "poster.jpg" if item.get("folder") else path.with_suffix(".jpg")
        try:
            from perfora.engines.foldericon import write_file
            write_file(target, image)
        except OSError as error:
            print(f"{title}: не удалось сохранить обложку ({error})", flush=True)
            continue
        if item.get("folder"):
            from perfora.engines.foldericon import set_folder_poster
            set_folder_poster(path, target)
        found += 1
        print(f"@@cover {target}", flush=True)
    rezka.close()
    print(f"Найдено обложек: {found} из {len(items)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
