"""Turn a downloaded poster into the Explorer icon of the title's folder (Windows)."""
import shutil
import struct
import subprocess
import sys
from pathlib import Path

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def _png_to_ico(png_bytes, target):
    """An .ico may simply wrap a 256×256 PNG (Windows Vista and newer)."""
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png_bytes), 6 + 16)
    target.write_bytes(header + entry + png_bytes)


def _attrib(*args):
    try:
        subprocess.run(["attrib", *args], capture_output=True, creationflags=CREATE_NO_WINDOW)
    except OSError:
        pass


def set_folder_poster(folder, poster):
    """folder/poster.jpg -> folder/folder.ico + desktop.ini. Never raises."""
    if sys.platform != "win32":
        return False
    try:
        folder, poster = Path(folder), Path(poster)
        ini = folder / "desktop.ini"
        if not poster.is_file():
            return False
        # A new file name per poster: Explorer caches icons by path, so reusing "folder.ico"
        # would keep showing the old picture.
        icon = folder / f"folder-{int(poster.stat().st_mtime)}.ico"
        old_icon = None
        if ini.exists():
            try:
                text = ini.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                text = ""
            import re
            match = re.search(r"IconResource=(folder[^,\r\n]*\.ico)", text)
            if not match:
                return False                    # someone else's icon — leave it alone
            if match[1] == icon.name and icon.is_file():
                return False                    # ours and up to date
            old_icon = folder / match[1]
            _attrib("-h", "-s", "-r", str(ini))
        ffmpeg = _ffmpeg()
        if not ffmpeg:
            return False
        png = folder / "folder-icon.tmp.png"
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(poster), "-vf",
             "scale=256:256:force_original_aspect_ratio=decrease,format=rgba,"
             "pad=256:256:(ow-iw)/2:(oh-ih)/2:color=0x00000000", "-frames:v", "1", str(png)],
            capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=60,
        )
        if not png.is_file():
            return False
        _png_to_ico(png.read_bytes(), icon)
        png.unlink(missing_ok=True)
        ini.write_text(f"[.ShellClassInfo]\r\nIconResource={icon.name},0\r\n"
                       "[ViewState]\r\nMode=\r\nVid=\r\nFolderType=Videos\r\n", encoding="utf-8")
        _attrib("+h", "+s", str(ini))
        _attrib("+h", str(icon))
        if old_icon is not None and old_icon != icon:
            _attrib("-h", str(old_icon))
            old_icon.unlink(missing_ok=True)
        _attrib("+h", str(poster))
        _attrib("+r", str(folder))          # read-only flag makes Explorer read desktop.ini
        try:
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x00002000, 0x0005, str(folder), None)  # UPDATEITEM, PATHW
            ctypes.windll.shell32.SHChangeNotify(0x00001000, 0x0005, str(folder.parent), None)  # UPDATEDIR
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception:  # noqa: BLE001 — a nicer folder is never worth a failed download
        return False
