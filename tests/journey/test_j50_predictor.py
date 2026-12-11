"""Ghost-text suggestions while typing (J13), done as a COMPILED predictor.

The earlier PowerShell-class predictor ran script on PSReadLine's background thread at every
keystroke and corrupted the runspace the Enter handler needs (B3/B13). This one is compiled C#
reading static tables, so it must (a) show ghost text, (b) never disturb Enter, (c) answer
exactly like the Python tables, (d) load fast, (e) not take away the user's history."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from shellmate.ipc.ps_client import _local_completions
from tests.journey import term as T
from tests.journey.flows import install_buffer_dump, read_buffer

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")
PREDICTOR = REPO / "shellmate" / "adapters" / "powershell_predictor.ps1"

# No quotes: the compiled predictor deliberately stays silent when a quote is present.
PARITY_INPUTS = [
    "git pu", "git ", "git", "Git pu", "git  pu", "git push", "git push --f", "git commit --am",
    "git push -", "git status --v", "git -", "docker ru", "docker run --r", "docker run -", "docker ",
    "kubectl ge", "kubectl get --n", "npm ru", "npm ", "git push origin --f", "git push --force --a",
    "unknowncmd --x", "ls -l", "git push origin main", " git pu ", "",
]


def _pwsh(script, env=None, timeout=90):
    import os

    e = dict(os.environ, **(env or {}))
    r = subprocess.run([T.find_pwsh(), "-NoProfile", "-NoLogo", "-Command", script],
                       capture_output=True, text=True, timeout=timeout, env=e, encoding="utf-8", errors="replace")
    return r


# ---- parity with the Python tables ---------------------------------------------------------
def test_compiled_answers_equal_the_python_answers(tmp_path):
    inputs = tmp_path / "inputs.json"
    inputs.write_text(json.dumps(PARITY_INPUTS), encoding="utf-8")
    script = (
        f". '{PREDICTOR}'; "
        f"$in = Get-Content -Raw '{inputs}' | ConvertFrom-Json; "
        "$out = @(); foreach ($i in $in) { $out += ,@([ShellMate.Predictor]::Complete([string]$i)) }; "
        "$out | ConvertTo-Json -Compress -Depth 4"
    )
    r = _pwsh(script, env={"LOCALAPPDATA": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    raw = json.loads(r.stdout.strip().splitlines()[-1])
    got = [list(x) if isinstance(x, list) else ([x] if x else []) for x in raw]
    # ConvertTo-Json flattens single-element arrays; normalise both sides the same way
    for typed, compiled in zip(PARITY_INPUTS, got):
        assert compiled == _local_completions(typed), f"{typed!r}: C# {compiled} != Python {_local_completions(typed)}"


def test_compiled_predictor_stays_silent_when_a_quote_is_present(tmp_path):
    r = _pwsh(f". '{PREDICTOR}'; ([ShellMate.Predictor]::Complete('git commit -m \"x\" --am')).Count",
              env={"LOCALAPPDATA": str(tmp_path)})
    assert r.stdout.strip().splitlines()[-1] == "0", r.stdout + r.stderr


# ---- load cost -----------------------------------------------------------------------------
def test_cached_load_is_fast(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    script = (f"$t=[Diagnostics.Stopwatch]::StartNew(); . '{PREDICTOR}'; $t.Stop(); "
              "'MS=' + [int]$t.Elapsed.TotalMilliseconds")
    first = _pwsh(script, env=env)       # compiles and writes the cache (slow, once)
    assert "MS=" in first.stdout, first.stdout + first.stderr
    cached = []
    for _ in range(2):
        r = _pwsh(script, env=env)
        cached.append(int(r.stdout.strip().splitlines()[-1].split("=")[1]))
    assert list((tmp_path / "ShellMate" / "cache").glob("predictor-*.dll")), "no cached assembly was written"
    # includes PowerShell importing PSReadLine in a non-interactive shell (~250 ms); a real
    # session has it loaded already. The point: far below the ~900 ms of compiling every start.
    assert min(cached) < 600, f"cached predictor load took {cached} ms"


# ---- in a real terminal ---------------------------------------------------------------------
@pytest.fixture
def pw(user_env, tmp_path):
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="j50", settle=5.0)
    t.bufpath = tmp_path / "buffer.txt"
    t.marker = tmp_path / "git-ran.marker"
    # `git` is stubbed (a function beats the executable): typing git lines can never do real work
    t.run_silent(f"function global:git {{ Add-Content -Path '{t.marker}' -Value ($args -join ' ') }}", settle=1.0)
    install_buffer_dump(t, t.bufpath)
    yield t
    t.close()


def test_j13_ghost_text_appears_while_typing(pw):
    pw.type("git pu", delay=0.05)
    assert pw.wait_until(lambda: any("git push" in l for l in pw.lines()), timeout=8), pw.screen_text()
    pw.screenshot("ghost")
    pw.press("Esc")


def test_predictions_still_include_the_users_history_source(pw):
    out = pw.run("(Get-PSReadLineOption).PredictionSource.ToString()")
    assert "Plugin" in out and "History" in out, f"history predictions were switched off:\n{out}"


def test_enter_still_submits_while_a_ghost_suggestion_is_showing(pw):
    """B13 regression guard for the new predictor."""
    pw.type("git pu", delay=0.05)
    assert pw.wait_until(lambda: any("git push" in l for l in pw.lines()), timeout=8)
    pw.press("Enter")
    assert pw.wait_until(pw.marker.exists, timeout=10), "Enter did not submit the line"
    assert "exception occurred" not in pw.screen_text(), pw.screen_text()
    assert "pu" in pw.marker.read_text()


def test_rapid_typing_and_enter_five_times(pw):
    for i in range(5):
        pw.type(f"git pu{i}", delay=0.01)
        pw.press("Enter")
        time.sleep(0.6)
    assert pw.wait_until(lambda: len(pw.marker.read_text().splitlines()) >= 5 if pw.marker.exists() else False, timeout=15), (
        pw.marker.read_text() if pw.marker.exists() else "no commands ran"
    )
    assert "exception occurred" not in pw.screen_text(), pw.screen_text()


def test_tab_on_accepts_the_suggestion_in_one_press(user_env, home, tmp_path):
    cfg = home / "AppData" / "Roaming" / "ShellMate"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "config.yaml").write_text("ui:\n  tab_autocomplete: true\n", encoding="utf-8")
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="j50-tab", settle=5.0)
    try:
        buf = tmp_path / "buf.txt"
        install_buffer_dump(t, buf)
        t.type("git pu", delay=0.05)
        assert t.wait_until(lambda: any("git push" in l for l in t.lines()), timeout=8)
        t.press("Tab")
        assert t.wait_until(lambda: read_buffer(t, buf) in ("git push", "git pull"), timeout=10), read_buffer(t, buf)
    finally:
        t.close()


def test_tab_off_leaves_the_ghost_for_the_right_arrow(pw):
    pw.type("git pu", delay=0.05)
    assert pw.wait_until(lambda: any("git push" in l for l in pw.lines()), timeout=8)
    pw.press("Tab")
    time.sleep(1.5)
    assert read_buffer(pw, pw.bufpath) == "git pu", "Tab must stay native when the setting is off"
    pw.press("Right")                      # PSReadLine's own key accepts the inline suggestion
    time.sleep(0.8)
    assert read_buffer(pw, pw.bufpath).startswith("git pu") and len(read_buffer(pw, pw.bufpath)) > len("git pu")


# ---- the preview after Tab must not depend on a PowerShell job + Python spawn ----------------
def test_adapter_asks_the_daemon_directly_and_fast(user_env, daemon_guard):
    import re as _re

    sm_cmd = f'& "{sys.executable}" -m shellmate.cli.main'
    t = T.Terminal.launch(adapter=ADAPTER, env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(REPO),
                          name="j50-direct", settle=5.0)
    try:
        assert "ready (" in t.run(f"{sm_cmd} enable", timeout=90)
        # warm the daemon first, with a long timeout: right after `ready` it is still importing the AI
        # libraries in the background (the trade-off that makes `sm enable` take 1.4 s). A real session has
        # been up for a few seconds. In the product a too-slow answer just shows nothing.
        t.run("$null = Invoke-ShellMateDaemonPartial -Partial 'echo warmup' -Width 80 -TimeoutMs 30000", timeout=60)
        out = t.run(
            "$sw=[Diagnostics.Stopwatch]::StartNew(); "
            "$r = Invoke-ShellMateDaemonPartial -Partial 'git push --force' -Width 80; $sw.Stop(); "
            "'MS=' + [int]$sw.Elapsed.TotalMilliseconds; 'FIRST=' + @($r.preview_lines)[0].text",
            timeout=60,
        )
        ms = int(_re.search(r"MS=(\d+)", out).group(1))
        assert ms < 1000, f"asking the daemon took {ms} ms"
        assert "FIRST=[STOP]" in out, out
    finally:
        t.close()
