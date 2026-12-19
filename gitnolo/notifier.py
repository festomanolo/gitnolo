"""macOS notifications that carry the gitnolo logo.

`osascript -e 'display notification'` always shows the Script Editor icon, because macOS takes
the icon from the sending app. So a tiny applet, ~/.gitnolo/Gitnolo.app, is built once with our
icon: messages are queued as files and the applet posts them.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import time
from pathlib import Path

BUNDLE_ID = "com.festomanolo.gitnolo"
REVISION = "1"  # bump when the applet or the icon changes, so installed copies rebuild
ICON = Path(__file__).with_name("assets") / "gitnolo.icns"

_SCRIPT = """
on run
    set spool to (POSIX path of (path to home folder)) & ".gitnolo/notify/"
    repeat
        set queued to paragraphs of (do shell script "ls " & quoted form of spool & " | grep '[.]msg$' || true")
        if queued is {} then exit repeat
        repeat with entry in queued
            set f to spool & entry
            try
                set parts to paragraphs of (read POSIX file f as «class utf8»)
                do shell script "rm -f " & quoted form of f
                if item 3 of parts is "" then
                    display notification (item 2 of parts) with title (item 1 of parts)
                else
                    display notification (item 2 of parts) with title (item 1 of parts) sound name (item 3 of parts)
                end if
            on error
                do shell script "rm -f " & quoted form of f
            end try
        end repeat
        delay 1
    end repeat
end run
"""


def _home() -> Path:
    return Path.home() / ".gitnolo"


def ensure_app() -> Path:
    """Path of the applet, built or rebuilt if missing or outdated."""
    app = _home() / "Gitnolo.app"
    stamp = app / "Contents" / "Resources" / "gitnolo-revision"
    if stamp.is_file() and stamp.read_text() == REVISION:
        return app
    _home().mkdir(parents=True, exist_ok=True)
    tmp = _home() / f"build-{os.getpid()}.app"
    source = _home() / f"build-{os.getpid()}.applescript"
    try:
        source.write_text(_SCRIPT, encoding="utf-8")
        _run("osacompile", "-o", str(tmp), str(source))
        resources = tmp / "Contents" / "Resources"
        shutil.copyfile(ICON, resources / "applet.icns")
        (resources / "Assets.car").unlink(missing_ok=True)  # its icon would win over applet.icns
        plist = tmp / "Contents" / "Info.plist"
        info = plistlib.loads(plist.read_bytes())
        info.pop("CFBundleIconName", None)
        info.update(CFBundleIdentifier=BUNDLE_ID, CFBundleName="Gitnolo", CFBundleIconFile="applet", LSUIElement=True)
        plist.write_bytes(plistlib.dumps(info))
        (resources / "gitnolo-revision").write_text(REVISION)
        _run("codesign", "--force", "--sign", "-", str(tmp))  # editing the bundle broke its signature
        shutil.rmtree(app, ignore_errors=True)
        tmp.rename(app)
    finally:
        source.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
    return app


def _run(*cmd: str) -> None:
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)


def send(title: str, message: str, sound: str = "") -> bool:
    """Queue a notification and wake the applet. False if it could not be sent this way."""
    try:
        app = ensure_app()
        spool = _home() / "notify"
        spool.mkdir(exist_ok=True)
        lines = [" ".join(part.split())[:200] for part in (title, message, sound)]
        name = f"{time.time_ns()}-{os.getpid()}"
        tmp = spool / f"{name}.tmp"
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.rename(spool / f"{name}.msg")
        subprocess.Popen(["open", "-g", str(app)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False
