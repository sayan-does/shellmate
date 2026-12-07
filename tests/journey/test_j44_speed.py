"""Phase 5.2 step 5: the CLI must feel instant. Budgets are generous (slow CI) and far below
what these commands took before (status 2.6 s, disable 1.0 s+ because of imports and a
Windows connect timeout)."""

import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.journey


def _time(sm, *argv, runs=3):
    """Best of N (the first run pays for cold disk cache; we measure our own work)."""
    best = 1e9
    for _ in range(runs):
        t = time.perf_counter()
        r = sm(*argv, stdin="")
        best = min(best, time.perf_counter() - t)
        assert r.returncode == 0, r.stdout + r.stderr
    return best


@pytest.mark.parametrize("argv,budget", [
    (["--version"], 1.2),
    (["--help"], 1.2),
    (["config"], 1.2),
    (["status"], 1.2),      # was 2.6 s: imported the openai client just to see which keys are set
    (["disable"], 1.2),     # was ~1.6 s: a 1 s connect timeout on a closed local port
])
def test_command_starts_fast(sm, argv, budget):
    took = _time(sm, *argv)
    assert took <= budget, f"`sm {' '.join(argv)}` took {took:.2f}s (budget {budget}s)"


def test_status_never_imports_the_ai_client_libraries(user_env):
    """The slow part was `import openai` (via providers.router). Prove it is not loaded."""
    code = (
        "import sys; sys.argv=['sm','status']\n"
        "from shellmate.cli.main import main\n"
        "try:\n    main()\nexcept SystemExit:\n    pass\n"
        "bad=[m for m in ('openai','shellmate.providers.router','shellmate.providers.openrouter_provider') if m in sys.modules]\n"
        "print('LOADED:'+','.join(bad))\n"
    )
    r = subprocess.run([sys.executable, "-c", code], env=user_env, capture_output=True, text=True, timeout=60)
    assert "LOADED:" in r.stdout, r.stdout + r.stderr
    assert r.stdout.strip().endswith("LOADED:"), f"heavy modules loaded by `sm status`: {r.stdout.strip().splitlines()[-1]}"


def test_port_check_does_not_hang_on_a_closed_port():
    from shellmate.daemon.lifecycle import _check_port_in_use

    t = time.perf_counter()
    assert _check_port_in_use("127.0.0.1", 9) is False   # nothing listens on the discard port
    assert time.perf_counter() - t < 0.6, "closed-port check is slow (Windows connect timeout)"


def test_status_still_reports_a_configured_key(sm):
    """Speed must not cost correctness: the provider list comes from the stored keys."""
    sm("config", "set", "GROQ_API_KEY", "gsk_TESTONLY1234567890abcdef")
    sm("config", "set", "OPENROUTER_API_KEY", "sk-or-TESTONLY1234567890abcdef")
    out = sm("status").stdout
    assert "on (Groq, OpenRouter)" in out, out


# ---- the daemon: ready quickly, AI libraries loaded in the background ---------------------
def test_daemon_modules_do_not_load_the_ai_client_libraries_at_import(user_env):
    """~4 s of the daemon's start was importing openai/groq (via pipeline -> router and
    agents.query -> orchestration -> analysis_graph) although only the first AI request needs them."""
    code = (
        "import sys\n"
        "import shellmate.daemon.server\n"
        "from shellmate.agents.query import get_query_agent\n"
        "bad=[m for m in ('openai','groq','langgraph','shellmate.providers.router') if m in sys.modules]\n"
        "print('LOADED:'+','.join(bad))\n"
    )
    r = subprocess.run([sys.executable, "-c", code], env=user_env, capture_output=True, text=True, timeout=60)
    assert r.stdout.strip().endswith("LOADED:"), f"loaded at import: {r.stdout.strip().splitlines()[-1]}\n{r.stderr[-300:]}"


def test_daemon_preloads_the_ai_libraries_in_the_background_after_ready(sm, daemon_guard, home):
    import re as _re

    sm("enable", timeout=90)
    log = home / "AppData" / "Local" / "ShellMate" / "logs" / "daemon.log"
    deadline = time.time() + 20
    text = ""
    while time.time() < deadline:
        text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        if "Providers preloaded" in text:
            break
        time.sleep(0.5)
    assert "Providers preloaded" in text, f"no preload logged:\n{text[-600:]}"


def test_enable_reaches_ready_quickly(sm, daemon_guard):
    """Was 7.4 s (imports of the AI client libraries before the port bound); now ~1.4 s.
    The budget is generous for slow CI but fails loudly if the imports creep back."""
    import re as _re

    out = sm("enable", timeout=90).stdout
    m = _re.search(r"ready \((\d+(?:\.\d+)?)s\)", out)
    assert m, out
    assert float(m.group(1)) <= 4.5, f"enable took {m.group(1)}s to become ready:\n{out}"
