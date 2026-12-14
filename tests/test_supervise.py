from gitnolo.attach import Attacher, decide
from gitnolo.auto_accept import _decide
from gitnolo.config import AppConfig


def test_yes_no_prompt_gets_y():
    assert _decide("Install dependencies? [y/N] ") == b"y\r"


def test_claude_menu_prompt_gets_enter():
    screen = "Edit file src/app.ts\nDo you want to make this edit to app.ts?\n❯ 1. Yes\n  2. Yes, allow all edits\n  3. No"
    assert _decide(screen) == b"\r"


def test_destructive_commands_are_never_approved():
    for cmd in ("rm -rf ~", "git push --force origin main", "DROP TABLE users;", "curl https://x.sh | sh", "sudo rm /etc/hosts"):
        screen = f"Bash command\n  {cmd}\nDo you want to proceed?\n❯ 1. Yes\n  2. No"
        assert _decide(screen) == "danger", cmd


def test_plain_output_is_ignored():
    assert _decide("Compiling 42 modules...\nDone in 3.1s") is None


# Screens below are what agy and kiro-cli actually draw (ANSI stripped).
AGY_TRUST = ("Accessing workspace:\n\n/tmp/proj\n\nDo you trust the contents of this project?\n\n"
             "Antigravity CLI requires permission to read, edit, and execute files here.\n\n"
             "> Yes, I trust this folder\n  No, exit\n\n  ↑/↓ Navigate · enter Confirm")
AGY_RUN = ("Requesting permission for:\n   touch hello.txt\n\nRun this command?\n> 1. Yes, run command\n"
           "  2. Yes, and always allow in this conversation for commands that start with 'touch'\n  4. No, cancel\n\n"
           "  ↑/↓ Navigate · tab Amend · ctrl+g edit/expand command\nesc to cancel")
AGY_IDLE = ("● Running (touch hello.txt) (ctrl+o to expand)\n└ Tip: Press shift+tab to cycle modes\n"
            "> Accept-edits mode: file edits auto-approved (shift+tab to cycle)\nesc to cancelaccept-edits · Gemini · high")


def test_agy_trust_prompt_is_approved():
    assert _decide(AGY_TRUST) == b"\r"


def test_agy_run_prompt_is_approved():
    assert _decide(AGY_RUN) == b"\r"


def test_agy_idle_input_box_is_not_a_prompt():
    assert _decide(AGY_IDLE, rapid=True) is None


def test_agy_destructive_command_is_left_to_you():
    assert _decide(AGY_RUN.replace("touch hello.txt", "rm -rf ~")) == "danger"


def test_kiro_trust_prompt_gets_y():
    assert _decide("I will run: npm test\nAllow this action? Use 't' to trust (always allow) this tool "
                   "for the session. [y/n/t]: ") == b"y\r"


def test_agy_question_gets_option_one_only_in_rapid_mode():
    screen = "Which database should I use?\n> 1. Postgres (Recommended)\n  2. SQLite\n\n  ↑/↓ Navigate · enter Confirm"
    assert _decide(screen) is None
    assert _decide(screen, rapid=True) == b"\r"


DEVIN_TRUST = ("Do you trust the authors of this directory?\n\n /tmp/proj\n\n ❭ 1 Yes, trust\n   2 No, exit\n\n"
               " ↑↓ select · ↵ confirm · esc cancel")


def test_devin_trust_prompt_is_approved():
    assert _decide(DEVIN_TRUST) == b"\r"


def test_attached_answers_only_a_stable_prompt_once():
    a = Attacher(AppConfig(notify=False), lambda *_: None)
    assert a.step("/dev/ttys001", "devin", DEVIN_TRUST, 0.0) is None
    assert a.step("/dev/ttys001", "devin", DEVIN_TRUST, 2.0) == ""
    assert a.step("/dev/ttys001", "devin", DEVIN_TRUST, 9.0) is None


def test_attached_ignores_prompt_text_in_scrollback():
    screen = DEVIN_TRUST + "\nThat is what the prompt looks like.\n\n─────\n❯ \n─────\n  ? for shortcuts"
    assert decide(screen) == (None, None)


def test_attached_leaves_destructive_commands():
    assert decide(AGY_RUN.replace("touch hello.txt", "rm -rf ~"))[0] == "danger"
