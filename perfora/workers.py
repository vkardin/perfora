"""Helper processes.

The GUI never downloads by itself: every download, check, search or conversion runs
as a child process "<app> --worker <name> ...". In the packaged exe the same exe is
started again; from source, the entry script is started with Python.
"""
import ctypes
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
PACKAGE_DIR = Path(__file__).resolve().parent
ROOT_DIR = Path(getattr(sys, "_MEIPASS", PACKAGE_DIR.parent))
ENTRY = PACKAGE_DIR.parent / "Perfora.pyw"
LOCAL = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
DATA_DIR = LOCAL / "Kinoflow2"

MODULES = {
    "rezka": "perfora.engines.rezka_season",
    "ytdlp": "yt_dlp",
    "playwright": "playwright",
    "search": "perfora.engines.search",
    "sniff": "perfora.engines.sniff",
    "player": "perfora.engines.player",
    "covers": "perfora.engines.covers",
    "tidy": "perfora.engines.tidy",
}


def worker_command(name):
    if FROZEN:
        return [sys.executable, "--worker", name]
    python = sys.executable
    if python.lower().endswith("pythonw.exe"):
        console = python[:-len("pythonw.exe")] + "python.exe"
        if Path(console).is_file():
            python = console
    return [python, "-X", "utf8", "-u", str(ENTRY), "--worker", name]


def worker_environment(profile=None):
    environment = dict(os.environ)
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["PYTHONUTF8"] = "1"
    if FROZEN or profile:
        environment.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(LOCAL / "ms-playwright"))
    if profile:
        # A second Chromium cannot share a profile with a running one, so every extra
        # browser gets its own profile with a copy of the site session.
        sandbox = DATA_DIR / "profiles" / profile
        session = DATA_DIR / "Chromium" / "rezka-session.json"
        target = sandbox / "Kinoflow2" / "Chromium" / "rezka-session.json"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if session.is_file():
                target.write_bytes(session.read_bytes())
        except OSError:
            pass
        environment["LOCALAPPDATA"] = str(sandbox)
    return environment


def _prepare_streams():
    for name, handle_id in (("stdout", -11), ("stderr", -12)):
        stream = getattr(sys, name)
        if stream is None:
            try:
                import msvcrt
                handle = ctypes.windll.kernel32.GetStdHandle(handle_id)
                stream = open(msvcrt.open_osfhandle(handle, os.O_WRONLY), "w", encoding="utf-8",
                              errors="replace", buffering=1)
            except (OSError, ValueError, AttributeError):
                stream = open(os.devnull, "w", encoding="utf-8")
            setattr(sys, name, stream)
        else:
            try:
                stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
            except (AttributeError, ValueError):
                pass


def run_worker(argv):
    import runpy

    _prepare_streams()
    if FROZEN:
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(LOCAL / "ms-playwright"))
    name, rest = argv[0], argv[1:]
    module = MODULES.get(name)
    code = 0
    try:
        if module is None:
            raise SystemExit(f"Неизвестный обработчик: {name}")
        sys.argv = [module, *rest]
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    except SystemExit as error:
        code = error.code
        if isinstance(code, str):
            print(code, file=sys.stderr, flush=True)
            code = 1
        elif code is None:
            code = 0
    except Exception as error:  # noqa: BLE001 — everything goes to the app log
        print(f"{type(error).__name__}: {error}", file=sys.stderr, flush=True)
        code = 1
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError, AttributeError):
            pass
    os._exit(int(code) if isinstance(code, int) else 1)


def find_ffmpeg():
    import shutil

    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None
