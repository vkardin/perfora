"""Online cinemas through their players: any season, any voice, no ads.

usage: player <url> --output <folder> [--season 1] [--start 1] [--voice "2 — Name"] [--quality 1080]
              [--follow] [--keep-srt] [--list] [--headless] [--minimized] [--visible]

1. The page and its player frames are read as HTML (engines/players.py): most players keep the whole
   playlist there. No browser, nothing plays, so no ads.
2. Pages that build the player with scripts open in the browser, muted and without pressing Play;
   the players unscramble their playlists themselves and hand them over.
3. Nothing found: the old way (engines/sniff.py) presses Play and catches the stream of one film.

Series land like Rezka downloads: <folder>/<Title>/S01 (Voice)/S01E01.mp4. Episodes already on disk
are skipped, so a repeated download (or a subscription) only brings the new ones.
"""
import argparse
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from perfora.engines import players

PRINT_LOCK = Lock()
FRAMES_SCRIPT = """() => {
    const g = window.pljssglobal;
    if (!g || !g.length) return null;
    const out = [];
    for (const p of g) { try { const f = p.api('file'); if (f) out.push(String(f)); } catch (e) {} }
    return out.length ? out : null;
}"""


def say(text):
    with PRINT_LOCK:
        print(text, flush=True)


def safe_name(value):
    from perfora.engines.rezka_season import safe_name as rezka_safe
    return rezka_safe(value)


# ------------------------------------------------------------------ finding the catalog
def read_frames(url, headless, minimized, visible, wait_seconds=30):
    """Open the page muted, let its players start (no Play press), take the playlists they unscrambled."""
    from playwright.sync_api import sync_playwright
    import os

    from perfora.engines.browser import launch
    from perfora.engines.sniff import clean_title, load_lazy_frames, scroll_to_player

    profile = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Kinoflow2" / "Chromium"
    with sync_playwright() as playwright:
        args = ["--mute-audio"]
        if minimized and not headless:
            args.append("--start-minimized")
        browser = launch(playwright, profile, headless=headless, args=args, viewport={"width": 1280, "height": 800})
        try:
            page = browser.pages[0] if browser.pages else browser.new_page()
            if not visible:
                browser.on("page", lambda popup: popup.close() if popup != page else None)
            say("Открываю страницу в браузере…")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            html = page.content()
            started = time.time()
            catalogs = {}
            while time.time() - started < wait_seconds:
                load_lazy_frames(page)
                scroll_to_player(page)
                for frame in page.frames:
                    key = frame.url
                    if not key or key in catalogs or key.startswith(("about:", "chrome-error:")):
                        continue
                    host = (urlsplit(key).hostname or "").lower()
                    if any(host == item or host.endswith("." + item) for item in players.NOT_PLAYERS):
                        continue
                    if players.TRAILER.search(key):
                        continue
                    found = None
                    try:
                        files = frame.evaluate(FRAMES_SCRIPT)
                    except Exception:  # noqa: BLE001 — the frame went away
                        files = None
                    for playlist in files or []:
                        catalog = players.build_catalog(playlist, key)
                        if catalog and (found is None or players.size(catalog) > players.size(found)):
                            found = catalog
                    if found is None and frame != page.main_frame:
                        try:
                            found = players.catalog_from_player(frame.content(), key)
                        except Exception:  # noqa: BLE001
                            found = None
                    if found:
                        catalogs[key] = found
                        say(f"Плеер {host}: список серий получен")
                if catalogs and time.time() - started > 6:
                    break               # give the other tabs a few seconds, then go
                page.wait_for_timeout(1500)
            catalog = players.merge(list(catalogs.values()))
            if catalog:
                catalog = players.finish(catalog, html, url)
                catalog["title"] = catalog["title"] or clean_title(page.title(), url)
            return catalog
        finally:
            browser.close()


def get_catalog(args):
    if not args.visible:
        try:
            catalog = players.find(args.url, log=say)
            if catalog:
                return catalog
        except Exception as error:  # noqa: BLE001 — the browser has a go next
            say(f"Без браузера не вышло ({type(error).__name__}), открываю страницу")
    try:
        return read_frames(args.url, args.headless and not args.visible, args.minimized, args.visible,
                           wait_seconds=120 if args.visible else 30)
    except Exception as error:  # noqa: BLE001
        say(f"Браузер не помог: {type(error).__name__}: {str(error)[:200]}")
        return None


# ------------------------------------------------------------------ downloading
def ffmpeg_path():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def parts_folder(folder):
    """Video and audio halves and the merge go here, hidden; the title folder only gets the result."""
    parts = folder / ".perfora"
    parts.mkdir(parents=True, exist_ok=True)
    try:
        from perfora.engines.foldericon import conceal
        conceal(parts)
    except Exception:  # noqa: BLE001
        pass
    return parts


def tidy_parts(folder):
    parts = folder / ".perfora"
    try:
        if parts.is_dir() and not any(parts.iterdir()):
            from perfora.engines.foldericon import reveal
            reveal(parts)
            parts.rmdir()
    except OSError:
        pass


def fetch_stream(link, referer, destination, label, quality, state):
    """One episode or film with yt-dlp; True when the file is in place."""
    from yt_dlp import YoutubeDL

    folder = destination.parent
    parts = parts_folder(folder)
    last = {"time": 0}

    def hook(info):
        if state.get("cancel"):
            raise KeyboardInterrupt
        if info.get("status") == "downloading":
            fragments = info.get("fragment_count")
            if fragments and info.get("fragment_index"):
                percent = int(100 * info["fragment_index"] / fragments)
            else:
                total = info.get("total_bytes") or info.get("total_bytes_estimate") or 0
                percent = int(100 * (info.get("downloaded_bytes") or 0) / total) if total else 0
            now = time.time()
            if now - last["time"] >= 0.5:
                last["time"] = now
                eta = info.get("eta")
                say(f"@@stats {label} {min(99, percent)} {int(info.get('speed') or 0)} "
                    f"{int(eta) if eta is not None else -1}")

    height = str(quality or "").strip()
    options = {
        "outtmpl": destination.stem + ".%(ext)s",
        "paths": {"home": str(folder), "temp": str(parts)},
        "http_headers": {"Referer": referer, "User-Agent": players.UA},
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
    ffmpeg = ffmpeg_path()
    if ffmpeg:
        options["ffmpeg_location"] = ffmpeg
    with YoutubeDL(options) as ydl:
        code = ydl.download([link])
    tidy_parts(folder)
    return code == 0 and destination.is_file()


def add_subtitles(episode, destination, label, embed):
    if not episode.get("subtitles"):
        return
    from perfora.engines import rezka_season
    rezka_season.EMBED_SUBTITLES["on"] = embed
    try:
        rezka_season.save_subtitles([tuple(item) for item in episode["subtitles"]], destination,
                                    episode.get("referer") or "")
        rezka_season.embed_subtitles(destination, label)
    except Exception as error:  # noqa: BLE001 — subtitles are a bonus
        say(f"{label} — субтитры не получены ({type(error).__name__})")


def save_poster(folder, poster, referer):
    if not poster:
        return
    from perfora.engines.sniff import save_poster as sniff_poster
    sniff_poster(folder, poster, referer)


def download_items(items, args, catalog):
    """items: [(label, episode, destination)]. Returns how many failed."""
    total = len(items)
    done = {"count": 0, "failed": 0}
    state = {}
    say(f"@@progress 0 {total}")

    def one(item):
        label, episode, destination = item
        try:
            if destination.is_file() and destination.stat().st_size:
                say(f"{label} — уже скачана, пропускаю")
                say(f"@@file {label} 100")
            else:
                link = players.pick_stream(episode["streams"], args.quality)
                say(f"Скачиваю {label}")
                if not fetch_stream(link, episode.get("referer") or catalog["player"], destination, label,
                                    args.quality, state):
                    raise RuntimeError("файл не появился")
                say(f"@@file {label} 100")
                add_subtitles(episode, destination, label, not args.keep_srt)
        except Exception as error:  # noqa: BLE001
            done["failed"] += 1
            say(f"@@file-error {label}")
            say(f"{label} — {type(error).__name__}: {str(error)[:300]}")
        with PRINT_LOCK:
            done["count"] += 1
            print(f"@@progress {done['count']} {total}", flush=True)

    workers = max(1, min(3, int(args.episode_workers or 1)))
    if workers == 1:
        for item in items:
            one(item)
    else:
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(one, items))
    return done["failed"]


def download_catalog(catalog, args):
    from perfora.engines.sniff import clean_title
    title = safe_name(clean_title(catalog.get("title") or "", args.url))
    voice = players.pick_voice(catalog, args.voice)
    if voice is None:
        say("Такой озвучки нет: нажми «Проверить» и выбери её из списка.")
        return 1
    many = len(catalog["voices"]) > 1 or voice["name"] != players.DEFAULT_VOICE
    root = Path(args.output) / title
    root.mkdir(parents=True, exist_ok=True)
    save_poster(root, catalog.get("poster"), args.url)

    if catalog["kind"] == "film":
        say(f"{title} — фильм")
        say(f"Озвучка: {voice['name']}")
        say(f"Папка: {root}")
        episode = voice["seasons"]["0"]["0"]
        name = f"{title} ({safe_name(voice['name'])})" if many else title
        failed = download_items([("Фильм", episode, root / f"{name}.mp4")], args, catalog)
        if not failed:
            say(f"Сохранено: {root}")
        return 1 if failed else 0

    seasons = sorted(int(key) for key in voice["seasons"])
    if args.season not in seasons:
        say(f"В озвучке «{voice['name']}» нет сезона {args.season}. Есть: {', '.join(map(str, seasons))}.")
        return 1
    chosen = [number for number in seasons if number == args.season or (args.follow and number > args.season)]
    items = []
    for season in chosen:
        episodes = voice["seasons"][str(season)]
        folder = root / (f"S{season:02d} ({safe_name(voice['name'])})" if many else f"S{season:02d}")
        for key in sorted(episodes, key=int):
            number = int(key)
            if season == args.season and number < args.start:
                continue
            label = f"S{season:02d}E{number:02d}"
            items.append((label, episodes[key], folder / f"{label}.mp4"))
    say(f"{title} — сезон {args.season}")
    say(f"Озвучка: {voice['name']}")
    if not items:
        say("Новых серий нет.")
        say("@@progress 1 1")
        return 0
    say(f"Папка: {root}")
    for season in chosen:
        (root / (f"S{season:02d} ({safe_name(voice['name'])})" if many else f"S{season:02d}")).mkdir(
            parents=True, exist_ok=True)
    failed = download_items(items, args, catalog)
    if failed == len(items):
        return 1
    say(f"Сохранено: {root}" + (f" (не скачалось: {failed})" if failed else ""))
    return 0


def print_catalog(catalog, args):
    from perfora.engines.sniff import clean_title
    title = clean_title(catalog.get("title") or "", args.url)
    catalog["title"] = title
    if catalog["kind"] == "film":
        say(f"{title} — фильм")
    else:
        say(f"{title} — сезон {args.season}")
    for line in players.voice_lines(catalog, args.season if catalog["kind"] == "series" else None):
        say(line)
    say("@@catalog " + json.dumps(players.summary(catalog), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--output", required=True)
    parser.add_argument("--season", type=int, default=1)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--voice", default="")
    parser.add_argument("--quality", default="1080")
    parser.add_argument("--episode-workers", type=int, default=1)
    parser.add_argument("--follow", action="store_true", help="И следующие сезоны, когда выйдут")
    parser.add_argument("--keep-srt", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--minimized", action="store_true")
    parser.add_argument("--visible", action="store_true")
    args = parser.parse_args()
    Path(args.output).mkdir(parents=True, exist_ok=True)

    catalog = get_catalog(args)
    if catalog:
        if args.list:
            print_catalog(catalog, args)
            return 0
        return download_catalog(catalog, args)

    say("Список серий не найден, ловлю поток из плеера.")
    from perfora.engines import sniff
    sys.argv = ["sniff", args.url, "--output", args.output, "--quality", str(args.quality)]
    sys.argv += [flag for flag, on in (("--list", args.list), ("--headless", args.headless),
                                       ("--minimized", args.minimized), ("--visible", args.visible)) if on]
    return sniff.main()


if __name__ == "__main__":
    sys.exit(main())
