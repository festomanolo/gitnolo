"""
Agent shims: agent CLIs (claude, devin, agy, codex, ...) typed in a terminal run under `gitnolo supervise`.

Small sh scripts in ~/.gitnolo/shims shadow the real binaries (the directory is put
first on PATH by a marked block in ~/.zshrc / ~/.bashrc). A shim hands interactive
chat sessions to the supervisor, which approves safe prompts and answers questions
with option 1; everything else (subcommands, print mode, pipes, already supervised
children) goes straight to the real binary.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from typing import Dict, List, Optional, Tuple

SHIM_DIR = os.path.expanduser("~/.gitnolo/shims")
MARK_BEGIN = "# >>> gitnolo agent shims >>>"
MARK_END = "# <<< gitnolo agent shims <<<"
RC_FILES = ("~/.zshrc", "~/.bashrc")

_HELP = ("-h", "--help", "-v", "-V", "--version")
_PRINT = ("-p", "--print", "--prompt") + _HELP

# agent binary -> (subcommands that pass through, flags that pass through).
# IDE launchers (cursor, windsurf, kiro, code) are not agents' terminals and are left alone.
AGENTS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {
    "claude": (("agents", "auth", "doctor", "install", "mcp", "plugin", "setup-token", "update", "upgrade"),
               _PRINT + ("--output-format", "--input-format")),
    "devin": (("acp", "auth", "cloud", "daemon", "desktop", "doctor", "forward", "help", "list", "ls", "mcp", "migrate",
               "models", "plugins", "rm", "rules", "sandbox", "setup", "skills", "ssh", "uninstall", "update", "version"),
              _PRINT),
    "agy": (("agent", "agents", "changelog", "help", "install", "mcp", "mic-serve", "models", "plugin", "plugins",
             "remote-control", "update"),
            _PRINT + ("--output-format", "--input-format")),
    "kiro-cli": ((),  # only `kiro-cli` and `kiro-cli chat ...` are wrapped, see _script
                 _HELP + ("--no-interactive", "-l", "--list-sessions", "--list-models")),
    "codex": (("exec", "e", "login", "logout", "mcp", "completion", "help", "update", "app-server", "mcp-server"), _HELP),
    "gemini": (("mcp", "extensions", "update"), _PRINT),
    "opencode": (("acp", "agent", "attach", "auth", "debug", "export", "github", "import", "mcp", "models", "providers",
                  "run", "serve", "session", "stats", "uninstall", "upgrade", "web"), _HELP),
    "cursor-agent": (("login", "logout", "mcp", "status", "update", "upgrade", "ls"), _PRINT),
    "copilot": (("help", "login", "logout", "mcp", "plugin", "update", "version"), _PRINT),
    "aider": ((), _HELP + ("-m", "--message")),
    "qwen": (("mcp", "extensions", "update"), _PRINT),
    "crush": (("run", "help", "logs", "update-providers"), _HELP),
    "amp": (("login", "logout", "mcp", "update", "threads"), _HELP + ("-x", "--execute")),
    "goose": (("configure", "info", "mcp", "run", "update", "help"), _HELP),
    "droid": (("exec", "mcp", "plugin", "update"), _HELP),
    "auggie": (("login", "logout", "mcp"), _PRINT),
}


def real_binary(name: str) -> Optional[str]:
    """The agent binary on PATH, skipping the shim directory."""
    path = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep)
                           if p and os.path.realpath(os.path.expanduser(p)) != os.path.realpath(SHIM_DIR))
    return shutil.which(name, path=path)


def gitnolo_command() -> str:
    """Absolute path of the running gitnolo entry point (gitnolo-x or gitnolo)."""
    argv0 = sys.argv[0] if sys.argv and sys.argv[0] else ""
    if argv0 and os.path.basename(argv0).startswith("gitnolo") and os.path.exists(argv0):
        return os.path.abspath(argv0)
    from . import edition

    return shutil.which("gitnolo" if edition.is_community() else "gitnolo-x") or "gitnolo-x"


def _q(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


def _script(name: str, real: str, gitnolo: str) -> str:
    subs, flags = AGENTS[name]
    lines = [
        "#!/bin/sh",
        f"# gitnolo shim: interactive {name} sessions run under `gitnolo supervise`",
        "# (safe prompts approved, questions answered with option 1). Remove with: gitnolo shims off",
        f"REAL={_q(real)}",
        '[ -x "$REAL" ] || { echo "gitnolo shim: $REAL is gone; run gitnolo shims on" >&2; exit 127; }',
        'if [ -n "$GITNOLO_SUPERVISED" ] || [ -n "$GITNOLO_NO_SHIM" ] || [ ! -t 0 ] || [ ! -t 1 ]; then exec "$REAL" "$@"; fi',
    ]
    if name == "kiro-cli":
        lines.append('case "$1" in ""|chat) ;; *) exec "$REAL" "$@";; esac')
    elif subs:
        lines.append(f'case "$1" in {"|".join(subs)}) exec "$REAL" "$@";; esac')
    lines += [
        'for a in "$@"; do',
        f'  case "$a" in {"|".join(flags)}) exec "$REAL" "$@";; esac',
        "done",
        f'exec {_q(gitnolo)} supervise --shim "$REAL" "$@"',
        "",
    ]
    return "\n".join(lines)


def _rc_block() -> str:
    return f'{MARK_BEGIN}\nexport PATH="$HOME/.gitnolo/shims:$PATH"\n{MARK_END}\n'


def _rc_paths() -> List[str]:
    paths = [os.path.expanduser(p) for p in RC_FILES]
    shell = os.path.basename(os.environ.get("SHELL", ""))
    # always cover the login shell's rc, even if the file does not exist yet
    return [p for p in paths if os.path.exists(p) or p.endswith("." + shell + "rc")]


def install() -> List[str]:
    """Write shims for the agents found on PATH and hook the rc files. Returns the wrapped agent names."""
    os.makedirs(SHIM_DIR, exist_ok=True)
    gitnolo = gitnolo_command()
    done = []
    for name in AGENTS:
        real = real_binary(name)
        if not real:
            continue
        path = os.path.join(SHIM_DIR, name)
        body = _script(name, real, gitnolo)
        try:
            with open(path) as f:
                same = f.read() == body
        except OSError:
            same = False
        if not same:
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        done.append(name)
    for rc in _rc_paths():
        try:
            text = open(rc).read() if os.path.exists(rc) else ""
        except OSError:
            continue
        if MARK_BEGIN in text:
            # an installer appended a PATH line after the block: move the block back to the end
            after = text.split(MARK_END, 1)[-1]
            if not re.search(r"^[^#\n]*\bPATH=", after, re.M):
                continue
            text = _strip_block(text)
            with open(rc, "w") as f:
                f.write(text)
        with open(rc, "a") as f:
            f.write(("\n" if text and not text.endswith("\n") else "") + "\n" + _rc_block())
    return done


def _strip_block(text: str) -> str:
    start = text.index(MARK_BEGIN)
    end = text.find(MARK_END, start)
    end = len(text) if end < 0 else end + len(MARK_END)
    return text[:start].rstrip("\n") + "\n" + text[end:].lstrip("\n")


def uninstall() -> None:
    for name in AGENTS:
        try:
            os.remove(os.path.join(SHIM_DIR, name))
        except OSError:
            pass
    for rc in (os.path.expanduser(p) for p in RC_FILES):
        try:
            text = open(rc).read()
        except OSError:
            continue
        if MARK_BEGIN not in text:
            continue
        with open(rc, "w") as f:
            f.write(_strip_block(text))


def status() -> List[Tuple[str, str, bool]]:
    """(agent, real binary or "", shim present) for each wrappable agent."""
    return [(n, real_binary(n) or "", os.path.exists(os.path.join(SHIM_DIR, n))) for n in AGENTS]


def active_in_shell() -> bool:
    """True when the shim directory is already first-ish on this process's PATH."""
    return any(os.path.realpath(os.path.expanduser(p)) == os.path.realpath(SHIM_DIR)
               for p in os.environ.get("PATH", "").split(os.pathsep))
