import argparse
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import Event
import json
import re
import shutil
import subprocess
from pathlib import Path
from os import environ
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, urlunsplit


def save_poster(rezka, folder):
    """Keep the Rezka poster next to the files so the library can show a cover."""
    target = folder / "poster.jpg"
    try:
        if target.is_file():
            from perfora.engines.foldericon import set_folder_poster
            set_folder_poster(folder, target)
            return
        image = rezka.soup.select_one(".b-sidecover img, .b-post__infotable_left img")
        url = image and (image.get("src") or image.get("data-src"))
        if not url:
            meta = rezka.soup.find("meta", property="og:image")
            url = meta and meta.get("content")
        if url:
            from urllib.request import Request, urlopen
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as response:
                from perfora.engines.foldericon import write_file
                write_file(target, response.read())
            from perfora.engines.foldericon import set_folder_poster
            set_folder_poster(folder, target)
    except Exception:  # noqa: BLE001 — a missing cover is never a reason to fail
        pass


def safe_name(value):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value)).strip(" .")[:80] or "_"


class BrowserRequests:
    def __init__(self, tab, headless=False):
        self.tab = tab
        self.headless = headless

    def get(self, url, **kwargs):
        self.tab.goto(url, wait_until="domcontentloaded", timeout=60000)
        if not self.headless:
            print("Если сайт просит проверку, пройди её в открытом окне.", flush=True)
        self.tab.locator(".b-post__title").first.wait_for(timeout=12000 if self.headless else 180000)
        html = self.tab.content()
        return SimpleNamespace(ok=True, text=html, content=html.encode("utf-8"))

    def post(self, url, data, **kwargs):
        result = self.tab.evaluate(
            """async ({url, data}) => {
                if (new URL(url).origin !== location.origin)
                    throw new Error("The site redirected to another domain.");
                const response = await fetch(url, {
                    method: "POST",
                    headers: {"X-Requested-With": "XMLHttpRequest"},
                    body: new URLSearchParams(data),
                    signal: AbortSignal.timeout(30000),
                });
                if (!response.ok) throw new Error("HTTP " + response.status);
                return await response.json();
            }""",
            {"url": url, "data": data},
        )
        return SimpleNamespace(json=lambda: result)


def quality_height(name):
    """'1080p Ultra' -> 1080, '4K' -> 2160, '2K' -> 1440, '720p' -> 720."""
    text = re.sub(r"<[^>]*>", "", str(name))
    if re.search(r"\b4k\b", text, re.IGNORECASE):
        return 2160
    if re.search(r"\b2k\b", text, re.IGNORECASE):
        return 1440
    match = re.search(r"\d{3,4}", text)
    return int(match[0]) if match else 0


def quality_rank(name):
    """Sort key: higher resolution first, 'Ultra' (higher bitrate) before plain at the same height."""
    return quality_height(name), "ultra" in str(name).lower()


class Streams(dict):
    """Quality -> links, plus the subtitles the site offered for the same episode."""
    subtitles = ()


# Rezka labels Ukrainian "ua"; players expect the ISO code "uk".
LANGUAGE_CODES = {"ua": "uk"}


def parse_subtitles(raw, codes):
    """'[Русский]https://…/ru.vtt,[English]https://…/en.vtt' -> [(code, url)]."""
    found = []
    if not isinstance(raw, str):
        return found
    codes = codes if isinstance(codes, dict) else {}
    for name, url in re.findall(r"\[([^\]]+)\](https?://[^,\s]+)", raw):
        code = re.sub(r"[^\w-]", "", str(codes.get(name) or name)).lower()[:12] or "sub"
        found.append((LANGUAGE_CODES.get(code, code), url))
    return found


def vtt_to_srt(text):
    blocks = []
    for block in re.split(r"\r?\n\r?\n", text.replace("\ufeff", "")):
        lines = [line for line in block.strip().splitlines() if line.strip()]
        timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing is None:
            continue
        start, end = (part.strip().split(" ")[0] for part in lines[timing].split("-->"))
        fix = lambda stamp: (stamp if stamp.count(":") == 2 else "00:" + stamp).replace(".", ",")
        blocks.append(f"{len(blocks) + 1}\n{fix(start)} --> {fix(end)}\n" + "\n".join(lines[timing + 1:]))
    return "\n\n".join(blocks) + "\n"


def save_subtitles(subtitles, destination, referer):
    """Subtitles next to the video, named so players pick them up: «S01E01 [max].ru.srt»."""
    if not subtitles:
        return
    import requests
    for code, url in subtitles:
        target = destination.with_name(f"{destination.stem}.{code}.srt")
        if target.is_file():
            continue
        try:
            response = requests.get(url, headers={"Referer": referer}, timeout=20)
            response.raise_for_status()
            text = response.content.decode("utf-8", errors="replace")
            target.write_text(vtt_to_srt(text) if "-->" in text and "WEBVTT" in text[:20] else text,
                              encoding="utf-8")
        except Exception:  # noqa: BLE001 — subtitles are a bonus, never a reason to fail
            continue


# Subtitles go inside the video by default; --keep-srt leaves them as files next to it.
EMBED_SUBTITLES = {"on": True}
ISO_639_2 = {"ru": "rus", "uk": "ukr", "en": "eng", "de": "deu", "fr": "fra", "es": "spa", "it": "ita",
             "pl": "pol", "pt": "por", "ja": "jpn", "ko": "kor", "zh": "chi", "tr": "tur", "be": "bel",
             "kk": "kaz", "he": "heb", "ar": "ara", "cs": "ces", "nl": "nld", "sv": "swe", "fi": "fin"}
LANGUAGE_TITLES = {"ru": "Русский", "uk": "Українська", "en": "English", "de": "Deutsch", "fr": "Français",
                   "es": "Español", "it": "Italiano", "pl": "Polski", "pt": "Português", "ja": "日本語",
                   "ko": "한국어", "zh": "中文", "tr": "Türkçe"}


def find_ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    from imageio_ffmpeg import get_ffmpeg_exe
    return get_ffmpeg_exe()


def subtitle_files(destination):
    import glob
    return sorted(destination.parent.glob(glob.escape(destination.stem) + ".*.srt"))


def embedded_subtitle_count(ffmpeg, video):
    probe = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(video)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return len(re.findall(r"(?m)^\s*Stream #\d+:\d+.*?: Subtitle:", probe.stderr.decode("utf-8", "replace")))


def has_subtitles(destination):
    """Subtitles already there: as .srt files next to the video, or inside it."""
    if subtitle_files(destination):
        return True
    try:
        return embedded_subtitle_count(find_ffmpeg(), destination) > 0
    except Exception:  # noqa: BLE001
        return False


def embed_subtitles(destination, label):
    """Put the .srt files next to the video inside it as subtitle tracks, then remove them.

    Nothing is re-encoded, so it takes seconds. If it fails (the file is open in a player),
    the .srt files simply stay where they are.
    """
    if not EMBED_SUBTITLES["on"]:
        return
    order = ["ru", "uk", "en"]
    code_of = lambda item: item.name[len(destination.stem) + 1:-4].lower()          # "ru", "ru-2", "uk"
    files = sorted(subtitle_files(destination), key=lambda item: (
        order.index(code_of(item).partition("-")[0]) if code_of(item).partition("-")[0] in order else len(order),
        code_of(item)))
    if not files:
        return
    temporary = destination.with_name(destination.stem + ".subs.part")
    try:
        ffmpeg = find_ffmpeg()
        offset = embedded_subtitle_count(ffmpeg, destination)
        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(destination)]
        for item in files:
            command += ["-sub_charenc", "UTF-8", "-i", str(item)]
        command += ["-map", "0"]
        for index in range(len(files)):
            command += ["-map", str(index + 1)]
        command += ["-c", "copy", "-c:s", "mov_text"]
        for index, item in enumerate(files):
            base, _, number = code_of(item).partition("-")
            title = LANGUAGE_TITLES.get(base, base) + (f" {number}" if number else "")
            stream = f"s:{offset + index}"           # the n-th subtitle track, not the n-th track overall
            # The first track (Russian when there is one) is on by default, the rest are a click away.
            default = "default" if offset == 0 and index == 0 else "0"
            command += [f"-metadata:s:{stream}", f"language={ISO_639_2.get(base, 'und')}",
                        f"-metadata:s:{stream}", f"title={title}",
                        f"-metadata:s:{stream}", f"handler_name={title}",
                        f"-disposition:{stream}", default]
        command += ["-movflags", "+faststart", "-f", "mp4", str(temporary)]
        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode or not temporary.is_file() or not temporary.stat().st_size:
            raise RuntimeError(result.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or "ffmpeg")
        temporary.replace(destination)
        for item in files:
            item.unlink(missing_ok=True)
        print(f"{label} — субтитры встроены в видео ({len(files)}).", flush=True)
    except Exception as error:  # noqa: BLE001 — keep the .srt files, the video is untouched
        temporary.unlink(missing_ok=True)
        print(f"{label} — не удалось встроить субтитры, оставил файлами рядом ({error}).", flush=True)


def stream_subtitles(stream):
    """[(code, url)] from an HdRezkaApi stream."""
    found = getattr(getattr(stream, "subtitles", None), "subtitles", None) or {}
    return [(LANGUAGE_CODES.get(str(code).lower(), str(code).lower()), info.get("link"))
            for code, info in found.items() if isinstance(info, dict) and info.get("link")]


def lookup_subtitles(browser_requests, rezka, season, episode, voice_id):
    """Ask the site only for the subtitle list; never raises, empty when there are none."""
    if browser_requests is not None:
        try:
            result = ajax_stream(browser_requests, rezka, season, episode, voice_id)
            return parse_subtitles(result.get("subtitle"), result.get("subtitle_lns"))
        except Exception:  # noqa: BLE001
            pass
    try:
        stream = (rezka.getStream(season, episode, translation=voice_id) if season is not None
                  else rezka.getStream(translation=voice_id))
        return stream_subtitles(stream)
    except Exception:  # noqa: BLE001
        return []


def ensure_subtitles(browser_requests, rezka, season, episode, voice_id, destination, referer, label):
    """For a file that is already there: fetch the subtitles it is missing."""
    if not has_subtitles(destination):
        subtitles = lookup_subtitles(browser_requests, rezka, season, episode, voice_id)
        if subtitles:
            save_subtitles(subtitles, destination, referer)
            print(f"{label} — докачаны субтитры: {', '.join(code for code, _ in subtitles)}.", flush=True)
    embed_subtitles(destination, label)


def api_videos(rezka, season, episode, voice_id):
    """Links through HdRezkaApi (no browser), with the subtitles of the same answer."""
    stream = (rezka.getStream(season, episode, translation=voice_id) if season is not None
              else rezka.getStream(translation=voice_id))
    videos = Streams(stream.videos or {})
    videos.subtitles = stream_subtitles(stream)
    return videos


def pick_qualities(videos, max_height):
    """Best first, nothing above max_height; if everything is above it, keep the smallest."""
    ordered = sorted(videos, key=quality_rank, reverse=True)
    if max_height:
        allowed = [name for name in ordered if quality_height(name) <= max_height]
        ordered = allowed or ordered[-1:]
    return Streams((name, videos[name]) for name in ordered)


def ajax_videos(browser_requests, rezka, season, episode, voice_id, max_height):
    """Ask the site for every quality of this episode, the same request its own player makes.

    No need to start the player, so the choice never depends on what it picked by default.
    """
    from HdRezkaApi import HdRezkaApi

    result = ajax_stream(browser_requests, rezka, season, episode, voice_id)
    if not result.get("success") or not result.get("url"):
        raise RuntimeError(result.get("message") or "сайт не отдал ссылки на видео")
    videos = {}
    for item in HdRezkaApi.clearTrash(result["url"]).split(","):
        match = re.match(r"\s*\[(.*?)\](.*)", item, re.DOTALL)
        if not match:
            continue
        name = re.sub(r"<[^>]*>", "", match[1]).strip()
        links = [link.strip() for link in match[2].split(" or ") if link.strip().endswith(".mp4")]
        if name and links and quality_height(name):
            videos.setdefault(name, []).extend(links)
    if not videos:
        raise RuntimeError("в ответе сайта нет ссылок на видео")
    streams = pick_qualities(videos, max_height)
    streams.subtitles = parse_subtitles(result.get("subtitle"), result.get("subtitle_lns"))
    return streams


def ajax_stream(browser_requests, rezka, season, episode, voice_id):
    """The raw answer of the site's own player request: links, subtitles."""
    page = rezka.page.text
    favs = rezka.soup.find(id="ctrl_favs")
    data = {"id": rezka.id, "translator_id": voice_id, "favs": favs.get("value", "") if favs else ""}
    if season is None:
        flags = re.search(r"initCDNMoviesEvents\(\s*\d+\s*,\s*\d+\s*,\s*(\d)\s*,\s*(\d)\s*,\s*(\d)", page)
        camrip, ads, director = flags.groups() if flags else ("0", "0", "0")
        data.update(is_camrip=camrip, is_ads=ads, is_director=director, action="get_movie")
    else:
        data.update(season=season, episode=episode, action="get_stream")
    result = browser_requests.post(f"{rezka.origin}/ajax/get_cdn_series/?t={int(time.time() * 1000)}", data).json()
    return result if isinstance(result, dict) else {}


def find_videos(browser_requests, rezka, season, episode, voice_id, voice_count, max_height, headless):
    """Full quality list from the site first; catching the player's stream is only a fallback."""
    label = f"S{season:02d}E{episode:02d}" if season is not None else "Фильм"
    try:
        videos = ajax_videos(browser_requests, rezka, season, episode, voice_id, max_height)
        extra = f", субтитры: {', '.join(code for code, _ in videos.subtitles)}" if videos.subtitles else ""
        print(f"{label} — доступно: {', '.join(videos)}; беру {next(iter(videos))}{extra}.", flush=True)
        return videos
    except Exception as error:  # noqa: BLE001
        print(f"{label} — список качеств не получен ({error}), ловлю поток из плеера.", flush=True)
    found = browser_video(browser_requests.tab, season, episode, voice_id, voice_count, max_height, headless)
    if not found:
        return found
    videos = Streams(found)
    videos.subtitles = lookup_subtitles(browser_requests, rezka, season, episode, voice_id)
    return videos


def stream_candidates(segment_url, segment_suffix, max_height):
    """Rezka keeps each quality in a file named by its height (…/720.mp4): try the bigger ones first."""
    segment = urlsplit(segment_url)
    path = segment_suffix.sub("", segment.path)
    caught = urlunsplit(segment._replace(path=path))
    match = re.search(r"/(\d{3,4})\.mp4$", path)
    if not match:
        return {f"{max_height}p" if max_height else "поток": [caught]}
    current = int(match[1])
    videos = {}
    for height in (2160, 1440, 1080, 720, 480, 360):
        if current < height <= (max_height or 1080):
            videos[f"{height}p"] = [urlunsplit(segment._replace(path=path[:match.start(1)] + f"{height}.mp4"))]
    videos[f"{current}p"] = [caught]
    return videos


def browser_video(tab, *args, **kwargs):
    """Find the stream, then stop the page player: ffmpeg downloads the file, the tab must not keep playing."""
    try:
        return _browser_video(tab, *args, **kwargs)
    finally:
        try:
            tab.evaluate("""() => {
                try { if (typeof window.jwplayer === "function") window.jwplayer().pause(true); } catch (e) {}
                document.querySelectorAll("video").forEach(video => { video.muted = true; video.pause(); });
            }""")
        except Exception:
            pass


def _browser_video(tab, season, episode, voice_id, voice_count, preferred_height, headless):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    selector = f'#translators-list [data-translator_id="{voice_id}"]'
    voices = tab.locator(selector)
    visible = tab.locator(selector + ":visible").first
    if voice_count > 1 or voices.count():
        try:
            visible.wait_for(state="visible", timeout=5000)
        except PlaywrightTimeout:
            # Some layouts keep a single translator control inside a collapsed menu.
            if voices.count() != 1:
                raise RuntimeError(f"Не удалось найти кнопку озвучки {voice_id} в плеере.")
            voice = voices.first
        else:
            voice = visible

        classes = (voice.get_attribute("class") or "").split()
        if "active" not in classes and voice.get_attribute("aria-selected") != "true":
            print(f"Выбираю озвучку {voice_id}", flush=True)
            if voice.is_visible():
                voice.click(timeout=5000)
            else:
                voice.evaluate("(element) => element.click()")
            try:
                tab.wait_for_function(
                    """selector => [...document.querySelectorAll(selector)].some(
                        el => el.classList.contains("active") || el.getAttribute("aria-selected") === "true"
                    )""",
                    arg=selector, timeout=12000,
                )
            except PlaywrightTimeout as error:
                raise RuntimeError(f"Плеер не подтвердил переключение на озвучку {voice_id}.") from error

    if season is not None:
        season_button = tab.locator(f'.b-simple_season__item[data-tab_id="{season}"]').first
        if season_button.is_visible():
            season_button.click(timeout=5000)
        episode_button = tab.locator(
            f'.b-simple_episode__item[data-season_id="{season}"][data-episode_id="{episode}"]:visible'
        ).first
        episode_button.wait_for(state="visible", timeout=10000)

    tab.locator("video").evaluate_all("(videos) => videos.forEach(video => video.pause())")
    segment_suffix = re.compile(r"(?<=\.mp4):hls:seg-\d+[^/]*\.ts$", re.IGNORECASE)

    def is_segment(request):
        return bool(segment_suffix.search(urlsplit(request.url).path))

    label = f"S{season:02d}E{episode:02d}" if season is not None else "Фильм"
    if not headless:
        print(f"{label} — если плеер на паузе, нажми Play в Chromium.", flush=True)
    try:
        with tab.expect_request(is_segment, timeout=12000 if headless else 30000) as initial:
            if season is not None:
                episode_button.click(timeout=5000)
            else:
                tab.locator("video").evaluate_all("(videos) => videos.forEach(v => v.play().catch(() => {}))")
            if headless:
                tab.locator("video").evaluate_all(
                    "(videos) => videos.forEach(video => video.play().catch(() => {}))"
                )
            play = tab.locator(".jw-display-icon-display, .vjs-big-play-button").first
            if play.is_visible():
                try:
                    play.click(timeout=1500)
                except PlaywrightTimeout:
                    pass
    except PlaywrightTimeout as error:
        raise RuntimeError("Плеер не запросил видеосегмент за 30 секунд.") from error

    # JW Player exposes the quality list after the first stream has started.
    quality_levels = tab.evaluate("""() => {
        if (typeof window.jwplayer !== "function") return null;
        const player = window.jwplayer();
        if (!player || typeof player.getQualityLevels !== "function") return null;
        return {
            levels: player.getQualityLevels() || [],
            current: player.getCurrentQuality()
        };
    }""")
    if not quality_levels or not quality_levels["levels"]:
        if preferred_height is not None:
            # The player started with its default quality; don't pass that off as the one asked for.
            return stream_candidates(initial.value.url, segment_suffix, preferred_height)
        if headless:
            raise RuntimeError("Для выбора качества нужно открыть плеер.")
        # Stop the current stream before listening for the selected quality.
        tab.locator("video").evaluate_all("(videos) => videos.forEach(video => video.pause())")
        print(
            f"{label} — открой меню качества в плеере и выбери максимальное разрешение. "
            "После выбора подожди, пока скрипт попросит нажать Play.",
            flush=True,
        )
        try:
            height = int(input("Какое разрешение выбрано? Введи число, например 1080: ").strip())
        except ValueError as error:
            raise RuntimeError("Введи высоту видео числом, например 1080.") from error
        if height <= 0:
            raise RuntimeError("Высота видео должна быть больше нуля.")
        try:
            with tab.expect_request(is_segment, timeout=45000) as pending:
                print("Нажми Play. Если видео уже играет, перемотай его вперёд.", flush=True)
            segment = urlsplit(pending.value.url)
        except PlaywrightTimeout as error:
            raise RuntimeError("Плеер не запросил сегмент после выбора качества.") from error
        mp4 = urlunsplit(segment._replace(path=segment_suffix.sub("", segment.path)))
        return {f"{height}p": [mp4]}

    choices = []
    for index, level in enumerate(quality_levels["levels"]):
        name = str(level.get("label") or "")
        if re.search(r"auto|авто", name, re.IGNORECASE):
            continue
        height = level.get("height")
        if not isinstance(height, (int, float)) or height <= 0:
            match = re.search(r"\b(\d{3,4})\s*p?\b", name, re.IGNORECASE)
            height = int(match[1]) if match else 0
        if height:
            bitrate = level.get("bitrate") or level.get("bandwidth") or 0
            choices.append((height, float(bitrate), index, name))
    if not choices:
        raise RuntimeError("Плеер не сообщил разрешение доступных потоков.")

    height, _, index, name = max(choices)
    print(f"{label} — выбираю {name or f'{height}p'}.", flush=True)
    if quality_levels["current"] == index:
        segment = urlsplit(initial.value.url)
        mp4 = urlunsplit(segment._replace(path=segment_suffix.sub("", segment.path)))
        return {f"{height}p": [mp4]}
    try:
        with tab.expect_request(is_segment, timeout=30000) as pending:
            tab.evaluate("""index => {
                const player = window.jwplayer();
                if (player.getCurrentQuality() !== index) player.setCurrentQuality(index);
                player.play(true);
            }""", index)
        segment = urlsplit(pending.value.url)
    except PlaywrightTimeout as error:
        raise RuntimeError("После выбора качества плеер не запросил видеосегмент.") from error
    mp4 = urlunsplit(segment._replace(path=segment_suffix.sub("", segment.path)))
    return {f"{height}p": [mp4]}


def browser_series_info(rezka, browser_requests):
    translators = {}
    for item in rezka.soup.select("#translators-list [data-translator_id]"):
        voice_id = item.get("data-translator_id", "")
        if voice_id.isdecimal():
            translators[voice_id] = item.get_text(" ", strip=True)
    if not translators:
        translators = {str(key): info.get("name") for key, info in rezka.translators.items()}

    series = {}
    endpoint = f"{rezka.origin}/ajax/get_cdn_series/"
    for voice_id, name in translators.items():
        try:
            result = browser_requests.post(
                endpoint, data={"id": rezka.id, "translator_id": voice_id, "action": "get_episodes"}
            ).json()
            episodes_html = result.get("episodes")
            if not isinstance(episodes_html, str) or not episodes_html.strip():
                raise RuntimeError("сайт не вернул список серий")
            from bs4 import BeautifulSoup

            episodes = {}
            for item in BeautifulSoup(episodes_html, "html.parser").select(
                ".b-simple_episode__item[data-season_id][data-episode_id]"
            ):
                season = item.get("data-season_id", "")
                episode = item.get("data-episode_id", "")
                if season.isdecimal() and episode.isdecimal():
                    episodes.setdefault(int(season), {})[int(episode)] = item.get_text(" ", strip=True)
            if not episodes:
                raise RuntimeError("в ответе сайта нет распознаваемых номеров серий")
            series[voice_id] = {"translator_name": name, "episodes": episodes}
        except Exception as error:
            if isinstance(error, RuntimeError):
                reason = str(error)
            else:
                reason = type(error).__name__
            print(f"Озвучка {voice_id} ({name or 'без названия'}): {reason}.", flush=True)
    if not series:
        raise RuntimeError("Сайт не вернул доступные серии ни для одной озвучки.")
    return series

def download_resumable(url, destination, label, referer, quality, started):
    import requests
    partial = destination.with_suffix(destination.suffix + ".part")
    metadata = destination.with_suffix(destination.suffix + ".resume.json")
    try:
        saved = json.loads(metadata.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    offset = partial.stat().st_size if partial.exists() else 0
    validator = saved.get("validator") if saved.get("quality") == quality else None
    if not validator:
        offset = 0
    headers = {"Referer": referer, "Accept-Encoding": "identity"}
    if offset:
        headers.update(Range=f"bytes={offset}-", **{"If-Range": validator})
    with requests.get(url, headers=headers, stream=True, timeout=(15, 30)) as response:
        if response.status_code == 416:
            if offset and offset == saved.get("total"):
                # The part is already complete. CDN nodes hand out different ETags and fresh
                # tokens, so trust the file itself — ffmpeg checks it right after this.
                return partial
            # Stale or foreign part: throw it away and start over instead of failing.
            response.close()
            partial.unlink(missing_ok=True)
            metadata.unlink(missing_ok=True)
            print(f"{label} — старая недокачанная часть не подошла, качаю заново.", flush=True)
            return download_resumable(url, destination, label, referer, quality, started)
        response.raise_for_status()
        if response.status_code == 206:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
            if not match or int(match[1]) != offset:
                raise RuntimeError("Сервер вернул неверный диапазон для докачки.")
            total = int(match[3])
        elif response.status_code == 200:
            offset = 0
            total = int(response.headers.get("Content-Length", 0))
        else:
            raise RuntimeError(f"Неожиданный ответ сервера: {response.status_code}")
        if total <= 0:
            raise RuntimeError("Сервер не сообщил размер файла.")
        tag = response.headers.get("ETag")
        if tag and tag.startswith("W/"):
            tag = None
        validator = tag or response.headers.get("Last-Modified")
        # Truncate old data before publishing replacement metadata.
        with partial.open("ab" if offset else "wb", buffering=4 * 1024 * 1024) as output:
            temp = metadata.with_suffix(".tmp")
            temp.write_text(json.dumps({"quality": quality, "validator": validator, "total": total}), encoding="utf-8")
            temp.replace(metadata)
            print(f"{label} — продолжение с {offset // 1048576} МиБ" if offset else f"Скачиваю {label}", flush=True)
            started.set()
            count, previous = offset, offset
            tick = time.monotonic()
            speed = None
            # 1 MiB pieces and no flush per piece: fewer system calls, the OS writes in big blocks.
            for chunk in response.iter_content(1024 * 1024):
                if not chunk:
                    continue
                output.write(chunk)
                count += len(chunk)
                now = time.monotonic()
                if now - tick >= 1:
                    current = (count - previous) / (now - tick)
                    speed = current if speed is None else 0.3 * current + 0.7 * speed
                    eta = int(max(0, total-count) / speed) if speed else -1
                    print(f"@@stats {label} {min(99, int(count*100/total))} {speed:.0f} {eta}", flush=True)
                    tick, previous = now, count
            if count != total:
                raise RuntimeError("Загрузка прервалась. Скачанная часть сохранена.")
    return partial


def transfer_episode(ffmpeg, videos, destination, label, series_url, verify_quality, started):
    """Download one file; the helper lock file is hidden while busy and removed afterwards."""
    lock_path = destination.with_suffix(".download.lock")
    try:
        return _transfer_locked(ffmpeg, videos, destination, label, series_url, verify_quality, started, lock_path)
    finally:
        try:
            lock_path.unlink()
        except OSError:
            pass          # another process still downloads this file — it cleans up itself


def _transfer_locked(ffmpeg, videos, destination, label, series_url, verify_quality, started, lock_path):
    import ctypes
    import msvcrt
    with lock_path.open("a+b") as lock:
        try:
            ctypes.windll.kernel32.SetFileAttributesW(str(lock_path), 0x2)   # hidden
        except (AttributeError, OSError):
            pass
        lock.seek(0)
        if not lock.read(1):
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError("Этот файл уже скачивается в другом окне.") from error
        try:
            qualities = sorted(videos, key=quality_rank, reverse=True)
            error = None
            for quality in qualities:
                for url in videos[quality]:
                    try:
                        if error is not None:
                            print(f"{label} — {quality} не отдаётся, пробую следующее.", flush=True)
                        partial = download_resumable(url, destination, label, series_url, quality, started)
                        check = subprocess.run(
                            [ffmpeg, "-nostdin", "-i", str(partial), "-t", "0", "-f", "null", "-"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                        )
                        log = check.stderr.decode("utf-8", errors="replace")
                        if check.returncode:
                            partial.unlink(missing_ok=True)
                            destination.with_suffix(destination.suffix + ".resume.json").unlink(missing_ok=True)
                            raise RuntimeError("Полученный файл повреждён, он удалён — следующая попытка скачает заново.")
                        if verify_quality:
                            # Films are often letterboxed (1920x800 is still "1080p"), so compare by width
                            # too, and never throw away a finished download over it — just say so.
                            dimensions = re.search(r"(?m)^\s*Stream #0:\d+[^\r\n]*Video:[^\r\n]*?\b(\d{2,5})x(\d{2,5})\b", log)
                            target = quality_height(quality)
                            if dimensions and target:
                                width, height = int(dimensions[1]), int(dimensions[2])
                                expected = round(target * 16 / 9)
                                if height != target and abs(width - expected) > expected * 0.06:
                                    print(f"{label} — сайт отдал {width}x{height} вместо {quality}, файл сохранён.",
                                          flush=True)
                        partial.replace(destination)
                        save_subtitles(getattr(videos, "subtitles", ()), destination, series_url)
                        embed_subtitles(destination, label)
                        destination.with_suffix(destination.suffix + ".resume.json").unlink(missing_ok=True)
                        print(f"@@file {label} 100", flush=True)
                        return
                    except Exception as failure:
                        error = failure
            raise RuntimeError(str(error or "Нет доступного видеопотока."))
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

def main():
    parser = argparse.ArgumentParser(description="Скачать доступные серии сезона.")
    parser.add_argument("url", help="Ссылка на страницу сериала")
    parser.add_argument("season", type=int, help="Номер сезона")
    parser.add_argument("--list", action="store_true", help="Показать озвучки и выйти")
    parser.add_argument("--quality", type=int, help="Ожидаемая высота видео, например 1080")
    parser.add_argument("--episode-workers", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--start-episode", type=int, default=1, help="Начать скачивание с этой серии")
    parser.add_argument("--episode", type=int, help="Скачать только указанную серию")
    parser.add_argument("--voice", help="ID озвучки из списка")
    parser.add_argument("--output", type=Path, default=Path(r"D:\Download\Films"))
    parser.add_argument("--minimized", action="store_true", help="Открыть Chromium свёрнутым")
    parser.add_argument("--headless", action="store_true", help="Запустить Chromium без окна")
    parser.add_argument("--browser", action="store_true", help="Открыть Chromium для ручной проверки сайта")
    parser.add_argument("--keep-srt", action="store_true", help="Субтитры файлами рядом, а не внутри видео")
    args = parser.parse_args()
    EMBED_SUBTITLES["on"] = not args.keep_srt
    if args.start_episode < 1:
        parser.error("Номер начальной серии должен быть положительным.")
    if args.quality is not None and (args.quality <= 0 or not args.browser):
        parser.error("--quality требует --browser и положительную высоту видео.")
    if not args.browser:
        return download(args)

    from playwright.sync_api import Error, sync_playwright
    import HdRezkaApi.api as rezka_api

    try:
        with sync_playwright() as playwright:
            profile = Path(environ.get("LOCALAPPDATA", str(Path.home()))) / "Kinoflow2" / "Chromium"
            from perfora.engines.browser import launch
            browser = launch(
                playwright, profile, headless=args.headless,
                args=["--mute-audio", "--autoplay-policy=no-user-gesture-required"]
                + (["--start-minimized"] if args.minimized and not args.headless else []),
            )
            session_file = profile / "rezka-session.json"
            domains = {"rezka.ag", "hdrezka.ag", "www.rezka.ag", "www.hdrezka.ag"}
            try:
                if session_file.is_file():
                    try:
                        saved = json.loads(session_file.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        saved = []
                    def cookie_key(cookie):
                        return cookie["domain"], cookie["path"], cookie["name"]

                    existing = {cookie_key(cookie) for cookie in browser.cookies()}
                    missing = [
                        cookie for cookie in saved
                        if cookie["domain"].lstrip(".") in domains
                        and (cookie["expires"] < 0 or cookie["expires"] > time.time())
                        and cookie_key(cookie) not in existing
                    ]
                    if missing:
                        browser.add_cookies(missing)
                tab = browser.pages[0] if browser.pages else browser.new_page()
                browser_requests = BrowserRequests(tab, args.headless)
                with patch.object(rezka_api, "requests", browser_requests):
                    return download(args, browser_requests)
            finally:
                try:
                    cookies = [c for c in browser.cookies() if c["domain"].lstrip(".") in domains]
                    if cookies and not args.headless:
                        temporary = session_file.with_suffix(".tmp")
                        temporary.write_text(json.dumps(cookies), encoding="utf-8")
                        temporary.replace(session_file)
                finally:
                    browser.close()
    except Error as error:
        if args.headless:
            return 3
        raise RuntimeError(str(error)) from error


def download_movie(args, rezka, browser_requests):
    voices = {}
    for item in rezka.soup.select("#translators-list [data-translator_id]"):
        key = item.get("data-translator_id", "")
        if key.isdecimal():
            voices[key] = item.get_text(" ", strip=True) or "Озвучка без названия"
    if not voices:
        voices = {str(key): value.get("name") or "Озвучка без названия"
                  for key, value in rezka.translators.items()}
    print(f"{rezka.name} — фильм", flush=True)
    for key, name in voices.items():
        print(f"  {key} — {name}", flush=True)
    if args.list:
        return 0
    voice_id = args.voice or (next(iter(voices)) if len(voices) == 1 else None)
    if voice_id not in voices:
        raise RuntimeError("Выбери озвучку фильма после проверки ссылки.")
    name = safe_name(rezka.name)
    folder = args.output / name
    folder.mkdir(parents=True, exist_ok=True)
    save_poster(rezka, folder)
    voice_suffix = "" if len(voices) == 1 and voices[voice_id] == "Озвучка без названия" else f" ({safe_name(voices[voice_id])}, {voice_id})"
    destination = folder / f"{name}{voice_suffix}.mp4"
    print(f"Папка: {folder.resolve()}", flush=True)
    if destination.is_file() and destination.stat().st_size:
        print("Фильм уже скачан.", flush=True)
        ensure_subtitles(browser_requests, rezka, None, None, voice_id, destination, rezka.url, "Фильм")
        print("@@progress 1 1", flush=True)
        return 0
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        from imageio_ffmpeg import get_ffmpeg_exe
        ffmpeg = get_ffmpeg_exe()
    print("@@progress 0 1", flush=True)
    try:
        videos = (find_videos(browser_requests, rezka, None, None, voice_id, len(voices),
                              args.quality, args.headless) if browser_requests else
                  api_videos(rezka, None, None, voice_id))
        if not videos:
            raise RuntimeError("Плеер не вернул ссылку на фильм.")
        transfer_episode(ffmpeg, videos, destination, "Фильм", rezka.url,
                         browser_requests is not None, Event())
    except Exception as error:
        print("@@file-error Фильм", flush=True)
        detail = re.sub(r"https?://\S+", "<URL>", str(error))
        print(f"Фильм — {type(error).__name__}: {detail}", flush=True)
        return 3 if args.headless else 1
    print("@@progress 1 1", flush=True)
    return 0


def download(args, browser_requests=None):
    page = urlsplit(args.url)
    if page.scheme != "https" or page.hostname not in {"rezka.ag", "hdrezka.ag", "www.rezka.ag", "www.hdrezka.ag"}:
        raise RuntimeError("Укажите HTTPS-ссылку на страницу Rezka.")

    from HdRezkaApi import HdRezkaApi

    from HdRezkaApi.types import TVSeries, Movie

    # The latest-episode route can return a different page from the series card.
    canonical_path = re.sub(r"-latest(?=\.html$)", "", page.path)
    canonical_url = urlunsplit(page._replace(path=canonical_path, fragment=""))
    diagnostics = []
    candidates = (args.url,) if args.browser else (canonical_url, args.url)
    for url in dict.fromkeys(candidates):
        rezka = HdRezkaApi(url)
        if browser_requests is not None:
            rezka.__dict__["page"] = browser_requests.get(rezka.url)
        if not rezka.ok:
            diagnostics.append(f"{urlsplit(url).path}: {type(rezka.exception).__name__}")
            continue
        soup = rezka.soup
        meta = soup.find("meta", property="og:type")
        if meta is not None and meta.get("content") in {"video.tv_series", "video.movie"}:
            break
        title = soup.select_one(".b-post__title")
        if title and "sof.tv.initCDNMoviesEvents" in rezka.page.text and (meta is None or not meta.get("content")):
            rezka.__dict__["type"] = Movie()
            break
        has_series_player = "sof.tv.initCDNSeriesEvents" in rezka.page.text
        if title and has_series_player and (meta is None or not meta.get("content")):
            # Supply the missing metadata only when the page has the series player.
            rezka.__dict__["type"] = TVSeries()
            break
        html_title = soup.title.get_text(" ", strip=True)[:100] if soup.title else "без заголовка"
        diagnostics.append(f"{urlsplit(url).path}: {html_title}")
    else:
        raise RuntimeError(
            "Сайт вернул страницу без распознаваемого плеера сериала. "
            + " | ".join(diagnostics)
            + "\nЕсли сайт показывает проверку, запусти скрипт с --browser."
        )

    if rezka.type == Movie:
        return download_movie(args, rezka, browser_requests)

    try:
        series_info = (browser_series_info(rezka, browser_requests)
                       if browser_requests is not None else rezka.seriesInfo)
    except (AttributeError, KeyError, ValueError) as error:
        raise RuntimeError(
            f"Карточка открылась, но библиотека не смогла прочитать список серий "
            f"({type(error).__name__})."
        ) from error

    series_url = url
    voices = {}
    for voice_id, info in series_info.items():
        for season, episodes in info["episodes"].items():
            if str(season) == str(args.season) and episodes:
                name = (info.get("translator_name") or "").strip() or "Озвучка без названия"
                voices[str(voice_id)] = (name, sorted(map(int, episodes)))

    if not voices:
        raise RuntimeError(f"Для сезона {args.season} не найдено доступных серий.")
    print(f"{rezka.name} — сезон {args.season}")
    all_episodes = set().union(*(episodes for _, episodes in voices.values()))
    for voice_id, (name, episodes) in voices.items():
        print(f"  {voice_id} — {name} ({len(episodes)}/{len(all_episodes)} серий)")
    if args.list:
        return 0

    voice_id = args.voice
    if voice_id is None:
        voice_id = next(iter(voices)) if len(voices) == 1 else input("ID озвучки: ").strip()
    if voice_id not in voices:
        raise RuntimeError("Укажите ID озвучки из списка.")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
        except ImportError as error:
            raise RuntimeError(
                "FFmpeg не найден. Установи его командой py -m pip install imageio-ffmpeg."
            ) from error
        ffmpeg = get_ffmpeg_exe()
    name, episodes = voices[voice_id]
    if args.episode is not None and args.episode not in episodes:
        raise RuntimeError("Эта серия недоступна в выбранной озвучке.")
    missing = sorted(all_episodes.difference(episodes))
    if missing:
        print("В этой озвучке отсутствуют серии " + ", ".join(map(str, missing)))
    season_name = f"S{args.season:02d}"
    if len(voices) != 1 or name != "Озвучка без названия":
        season_name += f" ({safe_name(name)}, {voice_id})"
    folder = args.output / safe_name(rezka.name) / season_name
    previous_folder = args.output / safe_name(rezka.name) / f"S{args.season:02d}" / f"{safe_name(name)} ({voice_id})"
    folder.mkdir(parents=True, exist_ok=True)
    save_poster(rezka, args.output / safe_name(rezka.name))
    print(f"Папка: {folder.resolve()}")
    failed = []
    preferred_height = args.quality
    selected = [args.episode] if args.episode is not None else [
        episode for episode in episodes if episode >= args.start_episode
    ]
    if not selected:
        raise RuntimeError("Начиная с указанного номера доступных серий нет.")
    completed = 0
    pending = {}

    def progress():
        print(f"@@progress {completed} {len(selected)}", flush=True)

    def report(label, error):
        detail = re.sub(r"https?://\S+", "<URL>", str(error)).splitlines()
        print(f"{label} — {type(error).__name__}: {detail[0] if detail else 'без подробностей'}", flush=True)
        failed.append(label)
        print(f"@@file-error {label}", flush=True)

    def collect(block=False):
        nonlocal completed
        if not pending:
            return
        finished = wait(pending, return_when=FIRST_COMPLETED).done if block else [
            future for future in pending if future.done()
        ]
        for future in finished:
            label = pending.pop(future)
            try:
                future.result()
            except Exception as error:
                report(label, error)
            completed += 1
            progress()

    def run_transfer(videos, destination, label, started):
        try:
            transfer_episode(ffmpeg, videos, destination, label, series_url,
                             browser_requests is not None, started)
        finally:
            started.set()

    progress()
    with ThreadPoolExecutor(max_workers=args.episode_workers) as pool:
        for episode in selected:
            collect()
            while len(pending) >= args.episode_workers:
                collect(block=True)
            if args.headless and failed:
                break
            label = f"S{args.season:02d}E{episode:02d}"
            suffix = " [max]" if browser_requests is not None else ""
            destination = folder / f"{label}{suffix}.mp4"
            existing = (destination, previous_folder / destination.name)
            present = next((path for path in existing if path.is_file() and path.stat().st_size), None)
            if present is not None:
                print(f"{label} уже скачана", flush=True)
                ensure_subtitles(browser_requests, rezka, args.season, episode, voice_id, present, series_url, label)
                completed += 1
                progress()
                continue
            try:
                print(f"Получаю ссылку на {label}", flush=True)
                if browser_requests is None:
                    videos = api_videos(rezka, args.season, episode, voice_id)
                else:
                    videos = find_videos(
                        browser_requests, rezka, args.season, episode, voice_id, len(voices),
                        preferred_height, args.headless,
                    )
                    if videos and preferred_height is None:
                        preferred_height = quality_height(next(iter(videos))) or None
                if not videos:
                    raise RuntimeError("Ответ сайта не содержит распознаваемых ссылок на видео.")
                started = Event()
                future = pool.submit(run_transfer, videos, destination, label, started)
                pending[future] = label
                started.wait()
            except Exception as error:
                report(label, error)
                completed += 1
                progress()
        while pending:
            collect(block=True)
    if args.headless and failed:
        return 3
    if failed:
        print("Ошибки загрузки: " + ", ".join(failed))
    return int(bool(failed))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit("\nОстановлено.")
    except (RuntimeError, ImportError, EOFError) as error:
        raise SystemExit(str(error))

































