"""Update check: asks PyPI (at most once a day, in the background) whether a newer gitnolo exists.

Community build only (the personal build is not on PyPI). Sends a plain GET to pypi.org with no
identifying data. Disable with config `update_check: false` or env GITNOLO_NO_UPDATE_CHECK=1.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from typing import Optional, Tuple

from . import __version__, edition
from .config import CONFIG_DIR

URL = "https://pypi.org/pypi/gitnolo/json"
CACHE = os.path.join(CONFIG_DIR, "update.json")
INTERVAL = 24 * 3600


def _parse(v: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v.split("+")[0].split("rc")[0])[:3])


def newer(latest: str, current: str) -> bool:
    try:
        return _parse(latest) > _parse(current)
    except ValueError:
        return False


def _load() -> dict:
    try:
        with open(CACHE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _refresh() -> None:
    try:
        import urllib.request
        req = urllib.request.Request(URL, headers={"User-Agent": "gitnolo-update-check"})
        with urllib.request.urlopen(req, timeout=3) as r:
            latest = json.load(r)["info"]["version"]
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump({"checked": time.time(), "latest": latest}, f)
    except Exception:
        try:  # back off a day after a failure so offline use never retries on every launch
            os.makedirs(CONFIG_DIR, exist_ok=True)
            data = _load()
            data["checked"] = time.time()
            with open(CACHE, "w") as f:
                json.dump(data, f)
        except OSError:
            pass


def upgrade_command() -> str:
    return "pipx upgrade gitnolo" if "pipx" in sys.prefix.replace("\\", "/").lower() else "pip install -U gitnolo"


def notice(enabled: bool = True) -> Optional[str]:
    """Text to show when a newer version is known; kicks off a background refresh when the cache is stale."""
    if not enabled or not edition.is_community() or os.environ.get("GITNOLO_NO_UPDATE_CHECK"):
        return None
    data = _load()
    if time.time() - float(data.get("checked", 0)) > INTERVAL:
        threading.Thread(target=_refresh, daemon=True).start()
    latest = data.get("latest", "")
    if latest and newer(latest, __version__):
        return f"{latest} available (you have {__version__}) · {upgrade_command()}"
    return None
