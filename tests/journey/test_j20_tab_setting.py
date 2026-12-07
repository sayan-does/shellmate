"""Phase 4: the opt-in 'Tab accepts ShellMate suggestions' setting (CLI side).

Default OFF. `sm config set tab on|off`; shown by `sm config --show` and `sm status`.
The adapter side (real keystrokes) is in test_j21_tab_adapter.py."""

import re

import pytest

pytestmark = pytest.mark.journey


def _yaml(home) -> str:
    f = home / "AppData" / "Roaming" / "ShellMate" / "config.yaml"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def test_default_is_off_and_visible_in_config_show(sm):
    r = sm("config", "--show")
    assert r.returncode == 0, r.stdout + r.stderr
    assert re.search(r"Tab autocomplete:\s*off", r.stdout, re.I), r.stdout


def test_turn_on_then_off_round_trip(sm, home):
    on = sm("config", "set", "tab", "on")
    assert on.returncode == 0, on.stdout + on.stderr
    assert "on" in on.stdout.lower() and "Tab" in on.stdout, on.stdout
    assert re.search(r"tab_autocomplete:\s*true", _yaml(home)), _yaml(home)
    assert re.search(r"Tab autocomplete:\s*on", sm("config", "--show").stdout, re.I)

    off = sm("config", "set", "tab", "off")
    assert off.returncode == 0
    assert re.search(r"tab_autocomplete:\s*false", _yaml(home)), _yaml(home)
    assert re.search(r"Tab autocomplete:\s*off", sm("config", "--show").stdout, re.I)


@pytest.mark.parametrize("word,expected", [("true", True), ("yes", True), ("1", True), ("ON", True),
                                           ("false", False), ("no", False), ("0", False), ("Off", False)])
def test_accepts_the_usual_spellings(sm, home, word, expected):
    r = sm("config", "set", "tab", word)
    assert r.returncode == 0, r.stdout + r.stderr
    want = "true" if expected else "false"
    assert re.search(rf"tab_autocomplete:\s*{want}", _yaml(home)), _yaml(home)


def test_rejects_nonsense_without_changing_anything(sm, home):
    sm("config", "set", "tab", "on")
    r = sm("config", "set", "tab", "maybe")
    assert r.returncode != 0, "a bad value was accepted"
    assert "on" in (r.stdout + r.stderr).lower() and "off" in (r.stdout + r.stderr).lower(), r.stdout + r.stderr
    assert re.search(r"tab_autocomplete:\s*true", _yaml(home)), "bad input changed the setting"


def test_long_key_name_works_too(sm, home):
    r = sm("config", "set", "TAB_AUTOCOMPLETE", "on")
    assert r.returncode == 0, r.stdout + r.stderr
    assert re.search(r"tab_autocomplete:\s*true", _yaml(home))


def test_status_shows_the_setting(sm):
    sm("config", "set", "tab", "on")
    r = sm("status")
    assert re.search(r"Tab autocomplete:?\s*on", r.stdout, re.I), r.stdout


# --- the install-time question (real terminal) -------------------------------------------
from tests.journey import term as T  # noqa: E402
from tests.journey.flows import interactive_install  # noqa: E402
from pathlib import Path  # noqa: E402

_REPO = Path(__file__).resolve().parents[2]
_needs_term = pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte, pwsh")


@_needs_term
@pytest.mark.parametrize("answer,expected", [("y", "true"), ("n", "false"), ("", "false")])
def test_install_asks_once_and_defaults_to_no(user_env, home, answer, expected):
    t = T.Terminal.launch(env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(_REPO), name=f"j20-install-{answer or 'enter'}")
    try:
        interactive_install(t, keys="n", tab=answer)
        t.screenshot("after-install")
    finally:
        t.close()
    assert re.search(rf"tab_autocomplete:\s*{expected}", _yaml(home)), _yaml(home)


def test_scripted_install_never_asks_and_leaves_tab_off(sm, home):
    r = sm("install", stdin="")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "accept ShellMate suggestions" not in r.stdout, "scripted install asked the Tab question"
    assert not re.search(r"tab_autocomplete:\s*true", _yaml(home))
