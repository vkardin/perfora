"""Following shows and channels: re-run the download, only new episodes/videos arrive.

Rezka: the season download skips episodes that are already on disk.
Player sites: the same, and later seasons are picked up as soon as the player lists them.
yt-dlp: each subscription keeps a download archive of seen videos.
"""
import time
import uuid

from ..workers import DATA_DIR

ARCHIVES = DATA_DIR / "archives"


def new_subscription(title, url, source, request):
    return dict(id=uuid.uuid4().hex[:10], title=title, url=url, source=source, season=request.season,
                voice=request.voice, quality=request.quality, audio_only=request.audio_only,
                folder=request.folder, created=time.time(), last_check=0, enabled=True)


def archive_path(subscription):
    ARCHIVES.mkdir(parents=True, exist_ok=True)
    return str(ARCHIVES / f"{subscription['id']}.txt")


def when(timestamp):
    if not timestamp:
        return "ещё не проверялось"
    minutes = int((time.time() - timestamp) // 60)
    if minutes < 1:
        return "проверено только что"
    if minutes < 60:
        return f"проверено {minutes} мин назад"
    hours = minutes // 60
    if hours < 24:
        return f"проверено {hours} ч назад"
    return time.strftime("проверено %d.%m в %H:%M", time.localtime(timestamp))
