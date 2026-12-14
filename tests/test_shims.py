import os
import stat
import subprocess

import pytest

from gitnolo import shims


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake HOME with fake agy / kiro-cli binaries and a fake gitnolo that records its argv."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    for name in ("agy", "kiro-cli", "gitnolo-x"):
        p = bin_dir / name
        p.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n')
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    (tmp_path / ".zshrc").write_text("export FOO=1\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SHELL", "/bin/zsh")
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    monkeypatch.setattr(shims, "SHIM_DIR", str(tmp_path / ".gitnolo" / "shims"))
    monkeypatch.setattr(shims, "RC_FILES", (str(tmp_path / ".zshrc"), str(tmp_path / ".bashrc")))
    monkeypatch.setattr(shims, "gitnolo_command", lambda: str(bin_dir / "gitnolo-x"))
    return tmp_path, bin_dir, log


def run_shim(home, name, *args, tty=True, env=None):
    """Runs a shim; `tty` fakes an interactive terminal by stubbing the `[ ! -t ]` checks."""
    tmp, _, log = home
    script = open(os.path.join(shims.SHIM_DIR, name)).read()
    if tty:
        script = script.replace('[ ! -t 0 ] || [ ! -t 1 ]', 'false')
    path = tmp / f"run-{name}"
    path.write_text(script)
    subprocess.run(["sh", str(path), *args], env={**os.environ, **(env or {})}, check=True)
    lines = log.read_text().splitlines()
    log.write_text("")
    return lines[-1]


def test_install_writes_shims_and_hooks_zshrc_once(home):
    tmp, bin_dir, _ = home
    assert shims.install() == ["agy", "kiro-cli"]
    shims.install()
    rc = (tmp / ".zshrc").read_text()
    assert rc.count(shims.MARK_BEGIN) == 1 and "export FOO=1" in rc
    assert not (tmp / ".bashrc").exists()  # not the login shell and not present: left alone
    assert f"REAL='{bin_dir}/agy'" in open(os.path.join(shims.SHIM_DIR, "agy")).read()


def test_real_binary_skips_the_shim_directory(home, monkeypatch):
    tmp, bin_dir, _ = home
    shims.install()
    monkeypatch.setenv("PATH", f"{shims.SHIM_DIR}:{bin_dir}:/usr/bin:/bin")
    assert shims.real_binary("agy") == str(bin_dir / "agy")


def test_interactive_agy_runs_under_supervise(home):
    _, bin_dir, _ = home
    shims.install()
    assert run_shim(home, "agy", "--continue") == f"gitnolo-x supervise --shim {bin_dir}/agy --continue"


def test_agy_subcommands_print_mode_and_pipes_pass_through(home):
    shims.install()
    assert run_shim(home, "agy", "update") == "agy update"
    assert run_shim(home, "agy", "-p", "hi") == "agy -p hi"
    assert run_shim(home, "agy", "hi", tty=False) == "agy hi"


def test_supervised_children_never_recurse(home):
    shims.install()
    assert run_shim(home, "agy", env={"GITNOLO_SUPERVISED": "1"}) == "agy "


def test_kiro_only_chat_is_supervised(home):
    _, bin_dir, _ = home
    shims.install()
    assert run_shim(home, "kiro-cli", "chat", "fix it") == f"gitnolo-x supervise --shim {bin_dir}/kiro-cli chat fix it"
    assert run_shim(home, "kiro-cli") == f"gitnolo-x supervise --shim {bin_dir}/kiro-cli"
    assert run_shim(home, "kiro-cli", "login") == "kiro-cli login"
    assert run_shim(home, "kiro-cli", "chat", "--no-interactive", "x") == "kiro-cli chat --no-interactive x"


def test_uninstall_removes_shims_and_rc_block(home):
    tmp, _, _ = home
    shims.install()
    shims.uninstall()
    assert not os.path.exists(os.path.join(shims.SHIM_DIR, "agy"))
    rc = (tmp / ".zshrc").read_text()
    assert shims.MARK_BEGIN not in rc and "export FOO=1" in rc
