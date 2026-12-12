"""Universal engine for sites without a yt-dlp extractor (online cinemas with embedded players).

First it reads the page and its player frames as plain HTML: Playerjs players (HDVB, Ashdi and
others) keep the stream link right there, so no browser starts and no ads play (engines/embeds.py).
Otherwise it opens the page in Chromium, starts the player, catches the video stream the player
requests (HLS .m3u8 / DASH .mpd / .mp4) inside any frame and downloads it with yt-dlp,
sending the same Referer/Origin/User-Agent/cookies the player used.

usage: sniff <url> --output <folder> [--quality 1080] [--headless] [--minimized] [--visible]
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

STREAM = re.compile(r"\.(m3u8|mpd)(?:$|[?#])|/manifest|master\.txt|playlist\.txt", re.IGNORECASE)
FILE = re.compile(r"\.mp4(?:$|[?#])", re.IGNORECASE)
ADS = re.compile(r"((?<![a-z])(ads?|adv)(?![a-z])|banner|vast|vpaid|preroll|midroll|doubleclick|googlesyndication|"
                 r"yandex\.ru/ads|mc\.yandex|adfox|adriver|betting|casino|1xbet|pin-up|trailer|promo)", re.IGNORECASE)
TITLE_JUNK = re.compile(r"\s*(смотреть|watch|онлайн|online|бесплатно|в хорошем качестве|hd|hdrezka|"
                        r"\|.*|—.*сайт.*|\(\s*\d{4}\s*\)\s*$)", re.IGNORECASE)


def say(text):
    print(text, flush=True)


def clean_title(raw, url):
    title = (raw or "").strip()
    title = re.split(r"\s[|•–—]\s", title)[0]
    title = re.sub(r"(?i)\s*смотреть.*$|\s*онлайн.*$|\s*watch.*$", "", title).strip(" .-—")
    if not title:
        title = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1] or urlsplit(url).hostname
        title = re.sub(r"^\d+-", "", title.removesuffix(".html")).replace("-", " ").strip()
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title)[:90].strip(" .") or "video"


class Catcher:
    def __init__(self):
        self.streams = []     # dicts: url, headers, kind
        self.seen = set()

    def on_request(self, request):
        url = request.url
        if url in self.seen or url.startswith(("blob:", "data:")):
            return
        kind = None
        if STREAM.search(urlsplit(url).path + ("?" + urlsplit(url).query if urlsplit(url).query else "")):
            kind = "stream"
        elif FILE.search(urlsplit(url).path) and request.resource_type in ("media", "xhr", "fetch", "other"):
            kind = "file"
        if kind is None or ADS.search(url):
            return
        self.seen.add(url)
        try:
            headers = request.all_headers()
        except Exception:  # noqa: BLE001
            headers = dict(request.headers)
        self.streams.append(dict(url=url, headers=headers, kind=kind, frame=request.frame.url if request.frame else ""))
        say(f"Нашёл поток: {urlsplit(url).hostname} ({kind})")

    def on_response(self, response):
        content_type = (response.headers or {}).get("content-type", "")
        if "mpegurl" in content_type.lower() or "dash+xml" in content_type.lower():
            request = response.request
            if request.url not in self.seen and not ADS.search(request.url):
                self.seen.add(request.url)
                self.streams.append(dict(url=request.url, headers=request.headers, kind="stream",
                                         frame=request.frame.url if request.frame else ""))
                say(f"Нашёл поток: {urlsplit(request.url).hostname} (playlist)")

    def best(self):
        streams = [s for s in self.streams if s["kind"] == "stream"] or self.streams
        if not streams:
            return None

        def score(stream):
            url = stream["url"].lower()
            # A height in the link (…/1080/…, 720p.m3u8) breaks ties toward the better variant.
            heights = [int(h) for h in re.findall(r"(?<!\d)(2160|1440|1080|720|480|360|240)(?!\d)", url)]
            return (("master" in url) * 3 + ("index" in url) + ("playlist" in url) - ("audio" in url) * 2
                    - ("subtit" in url) * 3 + max(heights, default=0) / 10000)
        return max(streams, key=score)


def click_players(page):
    """Press play: click the middle of every big frame / video on the page."""
    clicked = 0
    for frame in page.frames:
        try:
            element = frame.frame_element() if frame != page.main_frame else None
        except Exception:  # noqa: BLE001
            element = None
        try:
            box = element.bounding_box() if element else None
        except Exception:  # noqa: BLE001
            box = None
        if box and box["width"] >= 300 and box["height"] >= 160:
            try:
                page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                clicked += 1
            except Exception:  # noqa: BLE001
                pass
        try:
            frame.evaluate("""() => document.querySelectorAll('video').forEach(v => {
                v.muted = true; const p = v.play(); if (p) p.catch(() => {}); })""")
        except Exception:  # noqa: BLE001
            pass
    for selector in (".vjs-big-play-button", ".jw-display-icon-display", ".plyr__control--overlaid",
                     "[class*=play-button]", "[class*=PlayButton]", ".play", "#play"):
        for frame in page.frames:
            try:
                target = frame.locator(selector).first
                if target.count() and target.is_visible():
                    target.click(timeout=1500)
                    clicked += 1
            except Exception:  # noqa: BLE001
                pass
    return clicked


def load_lazy_frames(page):
    """Players whose link waits in data-src until a click (skomua and many others): load them now."""
    try:
        page.evaluate("""() => document.querySelectorAll('iframe').forEach(f => {
            const link = f.dataset.src || f.dataset.lazySrc || f.dataset.url;
            if (link && (!f.getAttribute('src') || f.getAttribute('src') === 'about:blank')) f.src = link;
        })""")
    except Exception:  # noqa: BLE001
        pass


def scroll_to_player(page):
    try:
        page.evaluate("""() => {
            const frames = [...document.querySelectorAll('iframe, video')]
                .filter(e => e.offsetWidth >= 300 && e.offsetHeight >= 160);
            if (frames[0]) frames[0].scrollIntoView({block: 'center'});
        }""")
    except Exception:  # noqa: BLE001
        pass


def catch_stream(url, headless, minimized, visible, wait_seconds):
    from playwright.sync_api import sync_playwright

    profile = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Kinoflow2" / "Chromium"
    catcher = Catcher()
    with sync_playwright() as playwright:
        args = ["--mute-audio", "--autoplay-policy=no-user-gesture-required"]
        if minimized and not headless:
            args.append("--start-minimized")
        from perfora.engines.browser import launch
        browser = launch(playwright, profile, headless=headless, args=args,
                         viewport={"width": 1280, "height": 800})
        try:
            browser.on("request", catcher.on_request)
            browser.on("response", catcher.on_response)
            page = browser.pages[0] if browser.pages else browser.new_page()

            def close_popup(popup):
                if popup != page:
                    try:
                        popup.close()
                    except Exception:  # noqa: BLE001
                        pass
            if not visible:
                browser.on("page", close_popup)
            say("Открываю страницу…")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            title = clean_title(page.title(), url)
            say(f"{title} — фильм")
            load_lazy_frames(page)
            try:
                poster = page.evaluate("""() => {
                    const m = document.querySelector('meta[property="og:image"]');
                    if (m && m.content) return m.content;
                    const img = [...document.images].filter(i => i.naturalHeight > i.naturalWidth * 1.2
                        && i.naturalWidth >= 150).sort((a, b) => b.naturalWidth - a.naturalWidth)[0];
                    return img ? img.src : null;
                }""")
            except Exception:  # noqa: BLE001
                poster = None
            if visible:
                say("Включи в открытом окне нужную серию или озвучку и нажми Play — я поймаю поток.")
            started = time.time()
            attempt = 0
            while time.time() - started < wait_seconds:
                if catcher.best() is not None:
                    time.sleep(3)          # let the master playlist / better variants arrive
                    break
                if not visible and attempt < 8:
                    scroll_to_player(page)
                    click_players(page)
                    attempt += 1
                page.wait_for_timeout(2500)
            stream = catcher.best()
            cookies = {}
            if stream:
                try:
                    for cookie in browser.cookies([stream["url"]]):
                        cookies[cookie["name"]] = cookie["value"]
                except Exception:  # noqa: BLE001
                    pass
            # Pause the page player — the download runs without it.
            for frame in page.frames:
                try:
                    frame.evaluate("() => document.querySelectorAll('video').forEach(v => v.pause())")
                except Exception:  # noqa: BLE001
                    pass
            return title, stream, cookies, poster
        finally:
            browser.close()


def download(stream, cookies, title, folder, quality, part="Фильм"):
    from yt_dlp import YoutubeDL

    headers = {}
    for key, value in (stream.get("headers") or {}).items():
        if key.lower() in ("referer", "origin", "user-agent", "authorization", "x-requested-with"):
            headers[key.title()] = value
    if "Referer" not in headers and stream.get("frame"):
        headers["Referer"] = stream["frame"]
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        ffmpeg = get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        ffmpeg = None
    state = {"last": 0}

    def hook(info):
        if info.get("status") == "downloading":
            total = info.get("total_bytes") or info.get("total_bytes_estimate") or 0
            done = info.get("downloaded_bytes") or 0
            fragments = info.get("fragment_count")
            if fragments and info.get("fragment_index"):
                percent = int(100 * info["fragment_index"] / fragments)
            else:
                percent = int(100 * done / total) if total else 0
            now = time.time()
            if now - state["last"] >= 0.5:
                state["last"] = now
                speed = int(info.get("speed") or 0)
                eta = int(info.get("eta") if info.get("eta") is not None else -1)
                say(f"@@stats {part} {min(99, percent)} {speed} {eta}")
        elif info.get("status") == "finished":
            say(f"@@file {part} 100")

    height = str(quality or "").strip()
    options = {
        "outtmpl": str(Path(folder) / f"{title}.%(ext)s"),
        "http_headers": headers,
        "format": (f"bv*[height<={height}]+ba/b[height<={height}]/bv*+ba/b" if height.isdecimal() else "bv*+ba/b"),
        "merge_output_format": "mp4",
        "progress_hooks": [hook],
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "windowsfilenames": True,
        "continuedl": True,
        "concurrent_fragment_downloads": 8,
        "retries": 10,
        "fragment_retries": 20,
    }
    if ffmpeg:
        options["ffmpeg_location"] = ffmpeg
    with YoutubeDL(options) as ydl:
        return ydl.download([stream["url"]])


def save_poster(folder, poster, referer):
    if not poster:
        return
    try:
        from urllib.request import Request, urlopen
        target = folder / "poster.jpg"
        if not target.exists():
            with urlopen(Request(poster, headers={"User-Agent": "Mozilla/5.0", "Referer": referer}),
                         timeout=20) as response:
                from perfora.engines.foldericon import write_file
                write_file(target, response.read())
        from perfora.engines.foldericon import set_folder_poster
        set_folder_poster(folder, target)
    except Exception:  # noqa: BLE001
        pass


def part_names(episodes):
    """Short names for the progress list (no spaces) and file names for each episode."""
    if len(episodes) == 1:
        return [("Фильм", None)]
    names = []
    for number, episode in enumerate(episodes, 1):
        file_name = clean_title(episode["name"].replace(" / ", " - "), f"x/{number:02d}")
        names.append((f"Часть{number}", file_name))
    return names


def download_direct(found, args):
    """The player gave its stream link in its own code: download it with no browser and no ads."""
    from perfora.engines.embeds import UA

    episodes = found["episodes"]
    title = clean_title(found["title"], args.url)
    say(f"{title} — фильм")
    if found["others"]:
        say(f"На странице ещё плееров: {found['others']}, беру первый")
    say(f"Поток: {urlsplit(episodes[0]['url']).hostname}")
    if args.list:
        say(json.dumps({"title": title, "stream": episodes[0]["url"],
                        "episodes": [e["name"] for e in episodes]}, ensure_ascii=False))
        return 0
    folder = Path(args.output) / title
    folder.mkdir(parents=True, exist_ok=True)
    say(f"Папка: {folder}")
    save_poster(folder, found["poster"], args.url)
    names = part_names(episodes)
    failed = 0
    say(f"@@progress 0 {len(episodes)}")
    for number, (episode, (part, file_name)) in enumerate(zip(episodes, names), 1):
        stream = dict(url=episode["url"], headers={"Referer": episode["referer"], "User-Agent": UA})
        try:
            code = download(stream, {}, file_name or title, str(folder), args.quality, part)
        except Exception as error:  # noqa: BLE001
            say(f"Не удалось скачать {episode['name'] or 'поток'}: {type(error).__name__}: {str(error)[:300]}")
            code = 1
        if code:
            say(f"@@file-error {part}")
            failed += 1
        say(f"@@progress {number} {len(episodes)}")
    if failed == len(episodes):
        say("Напрямую поток не отдался, пробую через плеер в браузере")
        return None
    say(f"Сохранено: {folder}")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--output", required=True)
    parser.add_argument("--quality", default="1080")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--minimized", action="store_true")
    parser.add_argument("--visible", action="store_true", help="Человек сам жмёт Play в окне")
    parser.add_argument("--list", action="store_true", help="Только найти поток")
    args = parser.parse_args()
    Path(args.output).mkdir(parents=True, exist_ok=True)
    if not args.visible:
        try:
            from perfora.engines.embeds import find
            found = find(args.url, args.quality, log=say)
        except Exception as error:  # noqa: BLE001 — any trouble here: the browser still has a go
            say(f"Без браузера не вышло ({type(error).__name__}), открываю плеер")
            found = None
        if found:
            code = download_direct(found, args)
            if code is not None:
                return code
    wait = 300 if args.visible else 75
    title, stream, cookies, poster = catch_stream(args.url, args.headless and not args.visible, args.minimized,
                                          args.visible, wait)
    if stream is None:
        say("Плеер не отдал видеопоток. Попробуй режим браузера «Окно» в настройках: "
            "тогда можно самому нажать Play и выбрать серию или озвучку.")
        return 3 if args.headless else 1
    say(f"Поток: {urlsplit(stream['url']).hostname}")
    if args.list:
        say(json.dumps({"title": title, "stream": stream["url"]}, ensure_ascii=False))
        return 0
    say("@@progress 0 1")
    folder = Path(args.output) / title          # one folder per title, like Rezka downloads
    folder.mkdir(parents=True, exist_ok=True)
    say(f"Папка: {folder}")
    save_poster(folder, poster, args.url)
    try:
        code = download(stream, cookies, title, str(folder), args.quality)
    except Exception as error:  # noqa: BLE001
        say("@@file-error Фильм")
        say(f"Не удалось скачать поток: {type(error).__name__}: {str(error)[:300]}")
        return 1
    if code:
        say("@@file-error Фильм")
        return 1
    say("@@progress 1 1")
    say(f"Сохранено: {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
