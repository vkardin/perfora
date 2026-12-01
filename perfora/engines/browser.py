"""Start the browser for site work: Google Chrome first, then Edge, then Playwright's Chromium.

Each browser gets its own Perfora profile next to `profile`, so your everyday Chrome
(its tabs, sign-ins and extensions) is never touched.
"""
from pathlib import Path

CHANNELS = (("chrome", "Chrome"), ("msedge", "Edge"))


def launch(playwright, profile, **options):
    profile = Path(profile)
    for channel, folder in CHANNELS:
        try:
            return playwright.chromium.launch_persistent_context(profile.parent / folder, channel=channel, **options)
        except Exception:  # noqa: BLE001 — this browser is not installed or refused to start: try the next one
            continue
    return playwright.chromium.launch_persistent_context(profile, **options)
