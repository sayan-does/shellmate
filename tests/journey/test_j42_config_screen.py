"""Phase 5.2 step 4e: `sm config` as plain rows, one line per change, one-line errors.
Also J05: the guided key entry, in a real terminal."""

import re
import sys
from pathlib import Path

import pytest

from tests.journey import term as T

pytestmark = pytest.mark.journey

BOX = "┌│└╭╰─┐┘╮╯"
SECRET = "gsk_TESTONLY1234567890abcdef"


def _lines(text):
    return [l for l in text.splitlines() if l.strip()]


# ---- the view ---------------------------------------------------------------------------
@pytest.mark.parametrize("argv", [["config"], ["config", "--show"]])
def test_view_is_two_plain_rows(sm, argv):
    r = sm(*argv)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = _lines(r.stdout)
    assert len(lines) <= 4, f"{len(lines)} lines:\n{r.stdout}"
    assert not any(ch in r.stdout for ch in BOX), r.stdout
    assert re.search(r"API key\s+none - add one: sm config key", r.stdout), r.stdout
    assert re.search(r"Tab accepts\s+off", r.stdout), r.stdout
    for gone in ("ShellMate Config", "Set up API keys", "Credentials", "Providers", "Settings:"):
        assert gone not in r.stdout, f"{gone!r} (old screen) still printed:\n{r.stdout}"


def test_view_masks_the_key_and_names_the_provider(sm):
    sm("config", "set", "GROQ_API_KEY", SECRET)
    out = sm("config").stdout
    assert re.search(r"API key\s+Groq \(gsk_\*+cdef\)", out), out
    assert SECRET not in out


# ---- changes: one line each --------------------------------------------------------------
def test_saving_a_key_is_one_line_and_masked(sm):
    r = sm("config", "set", "GROQ_API_KEY", SECRET)
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(_lines(r.stdout)) == 1 and r.stdout.strip().startswith("Saved GROQ_API_KEY"), r.stdout
    assert SECRET not in r.stdout and "gsk_" in r.stdout


def test_legacy_form_without_set_still_works(sm):
    r = sm("config", "GROQ_API_KEY", SECRET)
    assert r.returncode == 0 and "Saved GROQ_API_KEY" in r.stdout, r.stdout + r.stderr


def test_tab_change_is_one_line_with_the_new_wording(sm):
    on = sm("config", "set", "tab", "on")
    assert len(_lines(on.stdout)) == 1 and re.match(r"Tab accepts: on", on.stdout.strip()), on.stdout
    off = sm("config", "set", "tab", "off")
    assert re.match(r"Tab accepts: off", off.stdout.strip()), off.stdout


def test_advanced_dotted_setting_still_works_but_stays_out_of_the_view(sm):
    r = sm("config", "set", "cache.similarity_threshold", "0.95")
    assert r.returncode == 0 and len(_lines(r.stdout)) == 1, r.stdout + r.stderr
    assert "cache.similarity_threshold" in r.stdout and "0.95" in r.stdout
    assert "similarity" not in sm("config").stdout, "advanced settings must not clutter the view"


# ---- errors: one `sm:` line on stderr ---------------------------------------------------
@pytest.mark.parametrize("argv,needle", [
    (["config", "set", "FROBNICATE", "1"], "unknown setting"),
    (["config", "set", "tab", "maybe"], "on or off"),
    (["config", "key"], "keyboard"),
])
def test_errors_are_one_plain_line_on_stderr(sm, argv, needle):
    r = sm(*argv, stdin="")
    text = r.stdout + r.stderr
    assert r.returncode == 2, text
    assert len(_lines(text)) == 1 and text.lstrip().startswith("sm:") and needle in text, text
    assert r.stdout.strip() == "" and needle in r.stderr
    assert not any(ch in text for ch in BOX)


# ---- J05: guided key entry in a real terminal -----------------------------------------
REPO = Path(__file__).resolve().parents[2]
SMC = f'& "{sys.executable}" -m shellmate.cli.main'
needs_term = pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte, pwsh")


@pytest.fixture
def tty(user_env, home):
    env = {**user_env, "SM_NONINTERACTIVE": None, "SM_SKIP_KEY_CHECK": "1"}  # never hit the network
    t = T.Terminal.launch(env=env, cwd=str(REPO), name="j42", cols=80, rows=24)
    yield t
    t.close()


@needs_term
def test_j05_guided_key_entry_saves_a_key(tty, home):
    tty.paste(f"{SMC} config key")
    tty.press("Enter")
    assert tty.wait_for_text("Which provider?", timeout=40), tty.screen_text()
    assert not any(ch in tty.screen_text() for ch in BOX), tty.screen_text()
    tty.type("1")
    tty.press("Enter")
    assert tty.wait_for_text("Paste your Groq key", timeout=20), tty.screen_text()
    tty.paste(SECRET)
    tty.press("Enter")
    assert tty.wait_for_text("Saved Groq", timeout=20), tty.screen_text()
    tty.screenshot("guided-key")
    tty.press("Enter")                       # Enter at "Number" = finish
    assert tty.wait_for_text("Start ShellMate: sm enable", timeout=20), tty.screen_text()
    env_file = list(home.rglob(".env"))
    assert env_file and SECRET in env_file[0].read_text(encoding="utf-8"), "key was not written"
    shown = tty.run(f"{SMC} config", timeout=60)
    assert re.search(r"API key\s+Groq \(gsk_", shown), shown
    assert SECRET not in shown


@needs_term
def test_j05_bare_config_offers_to_add_a_key_and_can_be_declined(tty):
    tty.paste(f"{SMC} config")
    tty.press("Enter")
    assert tty.wait_for_text("Add an API key now?", timeout=40), tty.screen_text()
    tty.type("n")
    tty.press("Enter")
    tty.wait_for_idle(1.0, timeout=10)
    assert "Traceback" not in tty.screen_text()
