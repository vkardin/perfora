"""Search worker: python -m perfora.engines.search <source> <query>

Prints one JSON object per result: {"title", "url", "meta", "kind"}.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote_plus


def emit(**item):
    print(json.dumps(item, ensure_ascii=False), flush=True)


def duration_text(seconds):
    if not seconds:
        return ""
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def search_ytdlp(prefix, query, count=20):
    from yt_dlp import YoutubeDL

    options = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True}
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(f"{prefix}{count}:{query}", download=False)
    for entry in info.get("entries") or []:
        url = entry.get("url") or entry.get("webpage_url")
        if not url:
            continue
        if prefix == "ytsearch" and not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={url}"
        parts = [entry.get("channel") or entry.get("uploader") or "", duration_text(entry.get("duration"))]
        views = entry.get("view_count")
        if views:
            parts.append(f"{views:,} просмотров".replace(",", " "))
        emit(title=entry.get("title") or url, url=url, meta=", ".join(p for p in parts if p), kind="video")


def search_rezka(query, headless=True):
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

    profile = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Kinoflow2" / "Chromium"
    session = profile / "rezka-session.json"
    with sync_playwright() as playwright:
        from perfora.engines.browser import launch
        browser = launch(playwright, profile, headless=headless, args=["--mute-audio"])
        try:
            if session.is_file():
                try:
                    cookies = json.loads(session.read_text(encoding="utf-8"))
                    browser.add_cookies([c for c in cookies if c.get("domain", "").lstrip(".").endswith("rezka.ag")])
                except (OSError, ValueError):
                    pass
            tab = browser.pages[0] if browser.pages else browser.new_page()
            tab.goto(f"https://rezka.ag/search/?do=search&subaction=search&q={quote_plus(query)}",
                     wait_until="domcontentloaded", timeout=60000)
            try:
                tab.locator(".b-content__inline_items, .b-info__message").first.wait_for(timeout=15000)
            except PlaywrightTimeout:
                print("Rezka не показала результаты поиска — попробуй режим браузера «Окно» в настройках.",
                      file=sys.stderr, flush=True)
                return 3
            items = tab.evaluate("""() => [...document.querySelectorAll('.b-content__inline_item')].map(el => {
                const link = el.querySelector('.b-content__inline_item-link a');
                const info = el.querySelector('.b-content__inline_item-link div');
                const kind = el.querySelector('.entity');
                return {title: link ? link.textContent.trim() : '', url: link ? link.href : '',
                        meta: [kind ? kind.textContent.trim() : '', info ? info.textContent.trim() : '']
                              .filter(Boolean).join(', ')};
            })""")
            for item in items:
                if item["url"]:
                    kind = "series" if "/series/" in item["url"] or "/cartoons/" in item["url"] else "film"
                    emit(title=item["title"], url=item["url"], meta=item["meta"], kind=kind)
        finally:
            browser.close()
    return 0


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: search <youtube|soundcloud|rezka> <query>")
    source = sys.argv[1]
    query = " ".join(arg for arg in sys.argv[2:] if arg != "--visible")
    if source == "youtube":
        search_ytdlp("ytsearch", query)
    elif source == "soundcloud":
        search_ytdlp("scsearch", query)
    elif source == "rezka":
        return search_rezka(query, headless="--visible" not in sys.argv)
    else:
        raise SystemExit(f"Неизвестный источник поиска: {source}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
