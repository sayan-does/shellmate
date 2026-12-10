"""Phase 5.2 step 3b: the PowerShell adapter draws the preview (real pwsh, real keys).

`rm` is ALWAYS stubbed: `rm -rf /` really deletes the drive root in PowerShell."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.conftest import _port_listening  # noqa: F401
from tests.journey.test_j08_daemon_lifecycle import SM as SM_CMD
from tests.journey.flows import install_rm_stub

pytestmark = pytest.mark.journey

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")
MATCHER = REPO / "shellmate" / "rules" / "catastrophic_matcher.py"
needs_term = pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte, pwsh")


# ---- the script the adapter calls on Enter ------------------------------------------------
def _matcher(cmd, *extra):
    r = subprocess.run([sys.executable, str(MATCHER), cmd, *extra], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_matcher_script_returns_preview_lines_with_confirm():
    res = _matcher("rm -rf /")
    lines = res["preview_lines"]
    assert lines[0]["text"].startswith("[STOP] ") and lines[-1]["text"].strip().startswith("Press Enter again")
    assert [l["role"] for l in lines][0] == "caution" and lines[-1]["role"] == "caution"


def test_matcher_script_honours_width():
    res = _matcher("rm -rf /", "--width", "50")
    assert all(len(l["text"]) <= 50 for l in res["preview_lines"])
    assert not any("Why:" in l["text"] for l in res["preview_lines"])


def test_matcher_script_no_match_has_no_lines():
    res = _matcher("ls -la")
    assert res["matched"] is False and not res.get("preview_lines")


# ---- in a real terminal -------------------------------------------------------------------
@pytest.fixture
def pw(user_env, tmp_path):
    def make(cols=110, colour=False):
        # the fixture environment sets NO_COLOR=1; a test about colours must unset it (None = unset)
        env = {**user_env, "NO_COLOR": None} if colour else user_env
        t = T.Terminal.launch(adapter=ADAPTER, env=env, cwd=str(REPO), name=f"j33-{cols}", settle=4.0, cols=cols)
        ran = tmp_path / f"rm-ran-{cols}.marker"
        install_rm_stub(t, ran)  # SAFETY: proves rm is harmless before anything is typed
        t.ran = ran
        made.append(t)
        return t

    made = []
    yield make
    for t in made:
        t.close()


def _row_of(t, needle):
    for i, l in enumerate(t.lines()):
        if needle in l:
            return i
    return None


@needs_term
def test_block_draws_the_stop_preview_in_order_with_roles_as_colours(pw):
    t = pw(colour=True)
    t.type("rm -rf /")
    t.press("Enter")
    assert t.wait_for_text("[STOP]", timeout=20), t.screen_text()
    t.wait_for_idle(0.8, timeout=5)
    t.screenshot("block")
    assert not t.ran.exists(), "rm -rf / EXECUTED"
    rows = [_row_of(t, k) for k in ("[STOP] Deletes", "Why:", "Try:", "Press Enter again only if you are sure.")]
    assert all(r is not None for r in rows), t.screen_text()
    assert rows == sorted(rows) and rows[-1] - rows[0] <= 6, f"preview lines out of order/too spread: {rows}"
    assert "?" not in t.line(rows[0]), t.line(rows[0])
    red = t.style_of("[STOP]")["fg"]
    why = t.style_of("Why:")["fg"]
    green = t.style_of("Try:")["fg"]
    assert red in ("brightred", "red"), red
    assert green in ("brightgreen", "green"), green
    assert why in ("brightblack", "black", "default"), why   # dim
    t.press("Ctrl+C")


@needs_term
def test_no_color_prints_the_same_block_without_any_colour(pw):
    """B32: the README says "I want plain text: set NO_COLOR". The shell adapters ignored it."""
    t = pw()                                   # the fixture environment has NO_COLOR=1
    t.type("rm -rf /")
    t.press("Enter")
    assert t.wait_for_text("[STOP]", timeout=20), t.screen_text()
    t.wait_for_idle(0.8, timeout=5)
    for needle in ("[STOP]", "Why:", "Try:", "Press Enter again"):
        fg = t.style_of(needle)["fg"]
        assert fg == "default", f"{needle!r} is coloured ({fg}) although NO_COLOR is set"
    assert not t.ran.exists()
    t.press("Ctrl+C")


@needs_term
def test_narrow_terminal_gets_the_compact_block(pw):
    t = pw(cols=50)
    t.type("rm -rf /")
    t.press("Enter")
    assert t.wait_for_text("[STOP]", timeout=20), t.screen_text()
    t.wait_for_idle(0.8, timeout=5)
    assert _row_of(t, "Why:") is None, "narrow layout should drop Why"
    assert _row_of(t, "Try:") is not None
    assert not t.ran.exists()
    t.press("Ctrl+C")


@needs_term
def test_second_enter_after_the_block_is_the_explicit_confirm(pw):
    """First Enter blocks (never runs), a second Enter on the same line lets it through.
    The stub `rm` proves what ran."""
    t = pw()
    t.type("rm -rf /")
    t.press("Enter")
    assert t.wait_for_text("[STOP]", timeout=20)
    assert not t.ran.exists(), "ran on the FIRST Enter"
    t.press("Enter")
    assert t.wait_until(t.ran.exists, timeout=15), "the second Enter did not let it through"


# ---- B17: scripts run by path must use THEIR package, not a stale installed copy ---------------
@pytest.fixture
def stale_shellmate(tmp_path):
    """A fake old 'shellmate' package that would shadow the real one if it wins sys.path."""
    pkg = tmp_path / "stale" / "shellmate"
    (pkg / "ui").mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "ui" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "ui" / "annotations.py").write_text("# stale: no format_preview_lines\n", encoding="utf-8")
    return str(tmp_path / "stale")


def _run_script(script, args, stale, cwd):
    import os

    env = dict(os.environ, PYTHONPATH=stale, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True,
                          env=env, cwd=str(cwd), timeout=60)


def test_b17_matcher_uses_its_own_package_not_a_stale_one(stale_shellmate, tmp_path):
    r = _run_script(MATCHER, ["rm -rf /"], stale_shellmate, tmp_path)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["preview_lines"], "matcher ran against a stale shellmate package"


def test_b17_ps_client_uses_its_own_package_not_a_stale_one(stale_shellmate, tmp_path):
    client = REPO / "shellmate" / "ipc" / "ps_client.py"
    r = _run_script(client, ["--complete", "git pu"], stale_shellmate, tmp_path)
    assert r.returncode == 0, r.stderr
    assert "git push" in json.loads(r.stdout)["completions"]


# ---- the whole Tab flow with a real daemon (one Tab: the compiled predictor already shows the ghost text) ------------------------------------------------
from tests.journey.flows import install_buffer_dump, read_buffer  # noqa: E402


@needs_term
def test_tab_accept_of_a_dangerous_suggestion_shows_the_stop_preview(user_env, home, daemon_guard, tmp_path):
    cfg = home / "AppData" / "Roaming" / "ShellMate"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "config.yaml").write_text("ui:\n  tab_autocomplete: true\n", encoding="utf-8")
    env = {**user_env, "SM_NONINTERACTIVE": None}
    t = T.Terminal.launch(adapter=ADAPTER, env=env, cwd=str(REPO), name="j33-tab", settle=4.0, cols=110, rows=40)
    try:
        out = t.run(f"{SM_CMD} enable", timeout=90)
        assert "ready (" in out, out
        # a real session has had the daemon up for a few seconds; right after `ready` it is still
        # importing the AI libraries in the background, so warm it (long timeout) before the keys
        t.run("$null = Invoke-ShellMateDaemonPartial -Partial 'echo warmup' -Width 80 -TimeoutMs 30000", timeout=60)
        buf = tmp_path / "buf.txt"
        install_buffer_dump(t, buf)
        t.press("Ctrl+L")
        t.type("git push --f", delay=0.03)
        t.wait_for_idle(1.0, timeout=10)     # the ghost text is showing
        t.press("Tab")                       # ONE Tab accepts it
        assert t.wait_for_text("[STOP]", timeout=6), t.screen_text()   # was 25 s: it hid a slow job + Python spawn
        t.wait_for_idle(1.0, timeout=5)
        t.screenshot("tab-preview")
        assert read_buffer(t, buf) == "git push --force", "accepting the suggestion must keep the command"
        screen = t.screen_text()
        assert "history" in screen and "force-with-lease" in screen, screen
    finally:
        t.close()
