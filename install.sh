#!/bin/sh
# gitnolo community installer
#   curl -fsSL https://festomanolo.com/gitnolo/install.sh | sh
# Install and launch:
#   curl -fsSL https://festomanolo.com/gitnolo/install.sh | sh && gitnolo
# Uninstall:
#   curl -fsSL https://festomanolo.com/gitnolo/uninstall.sh | sh
set -eu

REPO="${GITNOLO_REPO:-https://github.com/festomanolo/gitnolo}"
REF="${GITNOLO_REF:-main}"
PREFIX="${GITNOLO_PREFIX:-$HOME/.gitnolo/app}"
BIN_DIR="${GITNOLO_BIN:-$HOME/.local/bin}"

say()  { printf '  \033[38;2;196;59;85m*\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mx\033[0m %s\n' "$1" >&2; exit 1; }

case "$(uname -s)" in
  Darwin|Linux) ;;
  *) fail "this installer supports macOS and Linux; on Windows run: pipx install gitnolo" ;;
esac
command -v git >/dev/null 2>&1 || fail "git is required"

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || fail "Python 3.9 or newer is required"

if command -v pipx >/dev/null 2>&1; then
  say "Installing gitnolo with pipx"
  pipx install --force "git+$REPO@$REF" || fail "pipx install failed"
  pipx ensurepath >/dev/null 2>&1 || true
  say "Next:  gitnolo   (open a new terminal if the command is not found)"
  exit 0
fi

say "Installing gitnolo into $PREFIX"
"$PY" -m venv "$PREFIX" || fail "could not create a virtual environment (install python3-venv)"
"$PREFIX/bin/python" -m pip install -q --upgrade pip >/dev/null 2>&1 || true
"$PREFIX/bin/python" -m pip install -q --upgrade "git+$REPO@$REF" || fail "installation failed"

mkdir -p "$BIN_DIR"
ln -sf "$PREFIX/bin/gitnolo" "$BIN_DIR/gitnolo"
say "Installed $("$PREFIX/bin/gitnolo" --version)"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) say "Add this to your shell profile:  export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
say "Next:  gitnolo   (first run connects sign-in and AI)"
