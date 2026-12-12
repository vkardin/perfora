"""Players that keep the stream link right in their own page.

Many cinema sites embed a Playerjs player (HDVB, Ashdi, Tortuga and others) whose page holds
`new Playerjs({file: ...})` with the real .m3u8 links. Reading that from HTML needs no browser,
takes a second and never starts the player's ads (VAST prerolls and midrolls live only in its JS).

find(url) returns None when the page has no such player; the browser engine takes over then.
"""
import html as htmllib
import json
import re
from urllib.parse import urljoin, urlsplit

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

IFRAME = re.compile(r"<iframe\b[^>]*>", re.IGNORECASE)
IFRAME_SRC = re.compile(r"""\b(?:data-src|data-lazy-src|data-url|src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
NOT_PLAYERS = ("t.me", "telegram.org", "youtube.com", "youtube-nocookie.com", "google.com", "facebook.com",
               "vk.com", "twitter.com", "x.com", "disqus.com", "googletagmanager.com", "doubleclick.net")
PLAYERJS = re.compile(r"new\s+Playerjs\s*\(", re.IGNORECASE)
FILE_FIELD = re.compile(r"""\bfile\s*:\s*(?P<q>['"`])(?P<v>.*?)(?<!\\)(?P=q)""", re.DOTALL)
QUALITY_LIST = re.compile(r"\[(?P<label>[^\]]*)\](?P<url>[^,\[]+)")
META = {
    "title": re.compile(r"""<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)""", re.IGNORECASE),
    "poster": re.compile(r"""<meta[^>]+property=["']og:image["'][^>]+content=["']([^"']+)""", re.IGNORECASE),
}
TITLE_TAG = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def _session():
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "uk,ru;q=0.9,en;q=0.8"})
    return session


def _get(session, url, referer=None):
    headers = {"Referer": referer} if referer else {}
    response = session.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    return response.text


def page_iframes(page_html, base):
    """Player frames of a page, lazy ones too (their link waits in data-src until a click)."""
    found = []
    for tag in IFRAME.findall(page_html):
        for link in IFRAME_SRC.findall(tag):
            link = htmllib.unescape(link.strip())
            if not link or link.startswith(("about:", "javascript:", "data:")):
                continue
            link = urljoin(base, link)
            host = (urlsplit(link).hostname or "").lower()
            if not host or any(host == item or host.endswith("." + item) for item in NOT_PLAYERS):
                continue
            if link not in found:
                found.append(link)
    return found


def _pick_quality(value, quality):
    """'[480p]url1,[1080p]url2' → the best link not above the chosen height."""
    variants = []
    for match in QUALITY_LIST.finditer(value):
        digits = re.search(r"\d{3,4}", match["label"])
        for link in match["url"].split(" or "):
            link = link.strip()
            if link.startswith("http"):
                variants.append((int(digits[0]) if digits else 0, link))
                break
    if not variants:
        return value.strip()
    limit = int(quality) if str(quality).isdecimal() else 10 ** 6
    fitting = [item for item in variants if item[0] <= limit]
    return max(fitting)[1] if fitting else min(variants)[1]


def _flatten(items, quality, prefix=""):
    """Playerjs file lists nest seasons and voices in "folder"; return plain episodes in order."""
    flat = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"<[^>]+>", "", str(item.get("title") or "")).strip()
        label = f"{prefix} / {title}".strip(" /") if title else prefix
        if isinstance(item.get("folder"), list):
            flat += _flatten(item["folder"], quality, label)
            continue
        link = str(item.get("file") or "").strip()
        if not link or link.startswith("#"):        # "#2…" links are scrambled by the player: leave to the browser
            continue
        link = _pick_quality(link, quality) if link.startswith("[") else link.split(" or ")[0].strip()
        if link.startswith("//"):
            link = "https:" + link
        if link.startswith("http"):
            flat.append(dict(name=label, url=link, poster=item.get("poster") or ""))
    return flat


def parse_playerjs(player_html, quality="1080"):
    """Episodes from a Playerjs page, or [] when there is none or its links are scrambled."""
    start = PLAYERJS.search(player_html)
    if not start:
        return []
    match = FILE_FIELD.search(player_html, start.end())
    if not match:
        return []
    value = match["v"].replace("\\/", "/").replace("\\'", "'").replace('\\"', '"').strip()
    if value.startswith("["):
        try:
            data = json.loads(value)
        except ValueError:
            data = None
        if isinstance(data, list):
            return _flatten(data, quality)
        return _flatten([dict(file=value)], quality)   # "[1080p]url,[720p]url" quality list
    return _flatten([dict(file=value)], quality)


def _meta(page_html, key):
    match = META[key].search(page_html)
    if match:
        return htmllib.unescape(match[1]).strip()
    if key == "title":
        match = TITLE_TAG.search(page_html)
        return htmllib.unescape(re.sub(r"\s+", " ", match[1])).strip() if match else ""
    return ""


def find(url, quality="1080", log=print):
    """{"title", "poster", "player", "episodes": [{name, url, referer}], "others": n} or None."""
    session = _session()
    page = _get(session, url)
    players = [url] if PLAYERJS.search(page) else page_iframes(page, url)
    for index, player in enumerate(players[:6]):
        try:
            player_html = page if player == url else _get(session, player, referer=url)
        except requests.RequestException:
            continue
        episodes = parse_playerjs(player_html, quality)
        if not episodes:
            continue
        for episode in episodes:
            episode["referer"] = player
        poster = _meta(page, "poster") or episodes[0].get("poster", "")
        if poster:
            poster = urljoin(url, poster)
        others = sum(1 for item in players[index + 1:] if item != player)
        log(f"Плеер {urlsplit(player).hostname}: ссылка на поток прямо в его коде, браузер не нужен")
        return dict(title=_meta(page, "title"), poster=poster, player=player, episodes=episodes, others=others)
    return None
