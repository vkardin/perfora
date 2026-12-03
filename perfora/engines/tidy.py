"""Tidy what is already downloaded: subtitles into the videos, folder icons and posters out of sight."""
import argparse
import os
import re
from pathlib import Path

from perfora.engines.foldericon import conceal
from perfora.engines.rezka_season import EMBED_SUBTITLES, embed_subtitles, subtitle_files


def our_icon(folder):
    """The icon file Perfora put into this folder, if the folder's desktop.ini is ours."""
    try:
        text = (folder / "desktop.ini").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    match = re.search(r"IconResource=(folder[^,\r\n]*\.ico)", text)
    return folder / match[1] if match else None


def main():
    parser = argparse.ArgumentParser(description="Упаковать уже скачанное.")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if not args.folder.is_dir():
        raise SystemExit(f"Папка не найдена: {args.folder}")
    EMBED_SUBTITLES["on"] = True

    videos, folders = [], []
    for root, _dirs, files in os.walk(args.folder):
        root = Path(root)
        if "desktop.ini" in files:
            folders.append(root)
        names = set(files)
        for name in files:
            if name.lower().endswith(".mp4") and any(
                    other.startswith(name[:-4] + ".") and other.lower().endswith(".srt") for other in names):
                videos.append(root / name)

    hidden = 0
    for folder in folders:
        icon = our_icon(folder)
        if icon is None:
            continue
        for item in (icon, folder / "poster.jpg"):
            if item.is_file():
                conceal(item)
                hidden += 1
    print(f"Спрятано иконок и постеров: {hidden}", flush=True)

    total = len(videos)
    print(f"Видео с субтитрами рядом: {total}", flush=True)
    print(f"@@progress 0 {max(total, 1)}", flush=True)
    packed = 0
    for number, video in enumerate(videos, 1):
        label = str(video.relative_to(args.folder))
        embed_subtitles(video, label)
        packed += not subtitle_files(video)
        print(f"@@progress {number} {total}", flush=True)
    if not total:
        print("@@progress 1 1", flush=True)
    print(f"Готово: субтитры встроены в {packed} из {total} видео.", flush=True)
    return 0 if packed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
