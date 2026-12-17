from conftest import git

from gitnolo import autoinit, issues
from gitnolo.messages import CO_AUTHOR, sign


def test_sign_keeps_only_our_co_author():
    msg = ("fix: x\n\nbody\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)\n\n"
           "Co-Authored-By: Claude <noreply@anthropic.com>\n")
    assert sign(msg) == f"fix: x\n\nbody\n\n{CO_AUTHOR}\n"
    assert sign(sign(msg)) == sign(msg)


def test_backfill_is_signed(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "T")
    git(tmp_path, "config", "user.email", "t@e.com")
    (tmp_path / "a.py").write_text("a = 1\n")
    assert autoinit.backfill(str(tmp_path)) == 1
    assert git(tmp_path, "log", "-1", "--format=%B").strip().endswith(CO_AUTHOR)


def test_issue_names_gitnolo_not_the_coding_agent():
    body = issues.draft_for("tests fail in foo", "r", "claude", "t").body
    assert "**gitnolo**" in body and "claude" not in body
