"""
Answer agents that gitnolo did not launch.

While a gitnolo process is running, agent CLIs found in Terminal.app tabs (started
plainly, before gitnolo, or without the shims) get the same treatment as
`gitnolo supervise`: safe prompts are approved, questions get option 1 once you
are away, destructive commands are left to you. The tab is read and typed into
through Terminal's AppleScript interface (macOS asks once for permission).

Agents already under `gitnolo supervise` are skipped, and a file lock keeps two
gitnolo processes from answering the same prompt. IDE chat panels and other
terminal apps cannot be reached this way.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Set, Tuple

from .agents import iter_procs
from .auto_accept import ANSI_RE, classify
from .config import CONFIG_DIR, AppConfig
from .shims import AGENTS

LOCK_FILE = os.path.join(CONFIG_DIR, "attach.lock")
POLL_SECONDS = 1.5
STABLE_SECONDS = 1.5   # a prompt must sit unchanged this long before it is answered
# A live prompt ends the screen. Without one of these in the last lines, the match is just text in the scrollback.
FOOTER = re.compile(r"esc(?: to)? (?:cancel|go back)|enter (?:to )?(?:select|confirm|submit|continue)|↵ confirm|"
                    r"↑/↓|↑↓|\[[yYnN]/[yYnN](?:/[tT])?\]\s*:?\s*$|\([yY]/[nN]\)\s*:?\s*$|\(yes/no\)\s*:?\s*$|"
                    r"press enter to", re.I)

_READ = """
on run argv
  set out to ""
  if application "Terminal" is not running then return out -- never launch it
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        try
          set d to tty of t
          -- closed tabs keep reporting their old tty, which macOS reuses: only tabs with live processes count
          if (argv contains d) and (count of processes of t) > 0 then
            set h to history of t
            if (length of h) > 6000 then set h to text -6000 thru -1 of h
            set out to out & (character id 30) & d & (character id 31) & h
          end if
        end try
      end repeat
    end repeat
  end tell
  return out
end run
"""

# `do script <text> in <tab>` types the text plus Return into whatever is running there.
_SEND = """
on run argv
  if application "Terminal" is not running then return ""
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is item 1 of argv and (count of processes of t) > 0 then
          do script (item 2 of argv) in t
          return "ok"
        end if
      end repeat
    end repeat
  end tell
end run
"""


def visible_tail(screen: str, lines: int = 30) -> str:
    rows = [r.rstrip() for r in ANSI_RE.sub("", screen).rstrip().split("\n")]
    return "\n".join(rows[-lines:])


def decide(screen: str) -> Tuple[Optional[str], Optional[bytes]]:
    """`classify`, but only for a prompt that is at the bottom of the tab right now."""
    tail = visible_tail(screen)
    if not FOOTER.search("\n".join([r for r in tail.split("\n") if r.strip()][-4:])):
        return None, None
    return classify(tail)


def _osascript(script: str, *args: str) -> str:
    res = subprocess.run(["osascript", "-e", script, *args], capture_output=True, text=True, timeout=15)
    if res.returncode:
        raise OSError(res.stderr.strip() or "osascript failed")
    return res.stdout


def agent_ttys() -> Dict[str, str]:
    """{tty: agent} for agent CLIs on a terminal that nothing of gitnolo's is supervising."""
    found: Dict[str, str] = {}
    for info in iter_procs(["pid", "name", "cmdline", "terminal"]):
        tty = info.get("terminal")
        cmd = info.get("cmdline") or []
        names = {os.path.basename(a).lower() for a in cmd[:2]} | {(info.get("name") or "").lower()}
        agent = next((a for a in AGENTS if a in names), None)
        if not tty or not agent:
            continue
        try:
            proc = info["_proc"]
            if proc.environ().get("GITNOLO_SUPERVISED"):
                continue
        except Exception:
            pass
        found[tty] = agent
    return found


def idle_seconds() -> float:
    """Seconds since the last keyboard or mouse input on this Mac; 0 (= present) when unknown."""
    try:
        out = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
        return int(m.group(1)) / 1e9 if m else 0.0
    except (OSError, subprocess.SubprocessError):
        return 0.0


def try_lock(fileobj) -> bool:
    """Non-blocking exclusive lock on an open file; works on POSIX and Windows."""
    try:
        if os.name == "nt":
            import msvcrt
            fileobj.seek(0)
            msvcrt.locking(fileobj.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fileobj, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except (OSError, ImportError):
        return False


class Attacher:
    def __init__(self, config: AppConfig, note: Callable[[str, str], None]):
        self.config = config
        self.note = note
        self.seen: Dict[str, Tuple[str, float]] = {}  # tty -> (prompt on screen, since)
        self.done: Set[Tuple[str, str]] = set()       # (tty, prompt) already handled
        self._lock_file = None

    def _own_lock(self) -> bool:
        if self._lock_file:
            return True
        os.makedirs(CONFIG_DIR, exist_ok=True)
        f = open(LOCK_FILE, "w")
        if not try_lock(f):
            f.close()
            return False
        self._lock_file = f
        return True

    def step(self, tty: str, agent: str, screen: str, now: float) -> Optional[str]:
        """Returns the text to type into the tab (Return is added by Terminal), or None."""
        kind, answer = decide(screen)
        if not kind:
            self.seen.pop(tty, None)
            self.done = {d for d in self.done if d[0] != tty}
            return None
        prompt = visible_tail(screen, 15)
        if self.seen.get(tty, ("", 0.0))[0] != prompt:
            self.seen[tty] = (prompt, now)
            return None
        waited = now - self.seen[tty][1]
        if (tty, prompt) in self.done or waited < STABLE_SECONDS:
            return None
        if kind == "choice":
            if not self.config.rapid_response or waited < self.config.rapid_choice_delay \
                    or idle_seconds() < self.config.rapid_away_seconds:
                return None
        self.done.add((tty, prompt))
        if kind == "danger":
            self._tell("warn", f"{agent} ({tty}): destructive command, approval left to you", urgent=True)
            return None
        self._tell("ok", f"{agent} ({tty}): " + ("answered its question with option 1" if kind == "choice" else "approved a prompt"))
        return "y" if answer == b"y\r" else ""

    def _tell(self, kind: str, text: str, urgent: bool = False) -> None:
        self.note(kind, text)
        if self.config.notify:
            from . import ui

            ui.notify("gitnolo", text, urgent=urgent)

    def run(self, stop: threading.Event) -> None:
        if sys.platform != "darwin":
            return
        while not stop.is_set():
            try:
                ttys = agent_ttys() if self._own_lock() else {}
                if ttys:
                    for block in _osascript(_READ, *ttys).split("\x1e")[1:]:
                        tty, _, screen = block.partition("\x1f")
                        text = self.step(tty, ttys.get(tty, "agent"), screen, time.time())
                        if text is not None:
                            _osascript(_SEND, tty, text)
            except (OSError, subprocess.SubprocessError) as e:
                self.note("warn", f"cannot reach Terminal tabs (System Settings > Privacy > Automation): {str(e)[:80]}")
                stop.wait(60.0)
            except Exception as e:  # keep the autopilot alive
                self.note("warn", f"attached supervision: {str(e)[:100]}")
                stop.wait(30.0)
            stop.wait(POLL_SECONDS)
        if self._lock_file:
            self._lock_file.close()
            self._lock_file = None
