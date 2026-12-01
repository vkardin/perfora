"""Updates from GitHub: every push to main publishes an installer and latest.json to the builds branch."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen

from .. import VERSION

BASE = "https://raw.githubusercontent.com/vkardin/perfora/builds/"
CAN_INSTALL = getattr(sys, "frozen", False) and os.name == "nt"


def parse(version):
    return tuple(int(part) for part in str(version).split(".") if part.isdecimal())


def is_newer(version, current=VERSION):
    return parse(version) > parse(current)


def _get(url, timeout=20):
    request = Request(f"{url}?t={int(time.time())}", headers={"User-Agent": f"Perfora/{VERSION}",
                                                             "Cache-Control": "no-cache"})
    return urlopen(request, timeout=timeout)


def latest():
    """{"version", "setup", "sha256", "size", "notes"} of the newest build."""
    with _get(BASE + "latest.json") as response:
        info = json.loads(response.read().decode("utf-8"))
    if not info.get("version") or not info.get("setup"):
        raise ValueError("в описании обновления нет версии")
    return info


def download(info, progress=None):
    """Fetch the installer into the temp folder and check its checksum."""
    folder = Path(tempfile.gettempdir()) / "Perfora-update"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / info["setup"]
    partial = target.with_suffix(".part")
    digest = hashlib.sha256()
    with _get(BASE + info["setup"], timeout=60) as response, partial.open("wb") as output:
        total = int(response.headers.get("Content-Length") or info.get("size") or 0)
        done = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if progress and total:
                progress(min(99, done * 100 // total))
    expected = (info.get("sha256") or "").lower()
    if expected and digest.hexdigest() != expected:
        partial.unlink(missing_ok=True)
        raise ValueError("файл обновления повреждён, попробуй ещё раз")
    partial.replace(target)
    return target


def install(setup):
    """Run the installer quietly; it replaces the app and starts it again."""
    subprocess.Popen([str(setup), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
