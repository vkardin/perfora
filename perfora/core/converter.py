"""ffmpeg presets for the converter page."""
import re
from pathlib import Path

PRESETS = {
    "phone": dict(
        title="Для телефона",
        hint="H.264 до 720p, небольшой файл, играет везде",
        suffix=" (телефон).mp4",
        args=["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
              "-vf", "scale='min(1280,iw)':-2", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"],
    ),
    "compact": dict(
        title="Сжать",
        hint="H.265, в 2–3 раза меньше без заметной потери",
        suffix=" (сжато).mp4",
        args=["-map", "0:v:0", "-map", "0:a?", "-c:v", "libx265", "-preset", "fast", "-crf", "26",
              "-tag:v", "hvc1", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"],
    ),
    "audio": dict(
        title="Только звук",
        hint="MP3 192 кбит/с — подкасты, музыка, лекции",
        suffix=".mp3",
        args=["-vn", "-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", "192k"],
    ),
    "remux": dict(
        title="Перепаковать в MP4",
        hint="Без перекодирования, за секунды: MKV/TS → MP4",
        suffix=" (mp4).mp4",
        args=["-map", "0", "-c", "copy", "-movflags", "+faststart"],
    ),
}


def output_path(source, preset):
    source = Path(source)
    return source.with_name(source.stem + PRESETS[preset]["suffix"])


def command(ffmpeg, source, preset):
    return [ffmpeg, "-hide_banner", "-y", "-i", str(source), *PRESETS[preset]["args"],
            "-progress", "pipe:1", "-nostats", str(output_path(source, preset))]


def parse_duration(line):
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", line)
    if match:
        hours, minutes, seconds = match.groups()
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    return None


def parse_position(line):
    match = re.fullmatch(r"out_time_(?:us|ms)=(\d+)", line.strip())
    if match:
        return int(match[1]) / 1_000_000
    return None
