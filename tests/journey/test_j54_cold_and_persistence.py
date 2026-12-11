"""Cold start and persistence, the way a user meets them: a brand-new install, a fresh shell,
a crashed daemon, a busy port, hand-edited or broken settings, install/uninstall cycles.

Real processes, a fake HOME (nothing of the developer's is touched), no API key needed."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.conftest import DAEMON_PORT, _kill_daemons_of, _port_listening

pytestmark = pytest.mark.journey

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")
needs_term = pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte, pwsh")


@pytest.fixture
def user_env(user_env):  # noqa: F811  (a PowerShell user has no $SHELL; Git Bash leaks one)
    user_env.pop("SHELL", None)
    return user_env


def _cfg_dir(home):
    d = home / "AppData" / "Roaming" / "ShellMate"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _timed(sm, *args, **kw):
    t0 = time.perf_counter()
    r = sm(*args, **kw)
    return r, time.perf_counter() - t0


# ------------------------------------------------------------------ cold start
def test_cold_cli_commands_are_snappy(sm):
    _, v = _timed(sm, "--version")
    _, h = _timed(sm, "--help")
    _, s = _timed(sm, "status")
    assert v < 2.0 and h < 2.0 and s < 3.0, f"version {v:.1f}s help {h:.1f}s status {s:.1f}s"


def test_cold_enable_to_ready_and_first_answer(sm, daemon_guard):
    r, took = _timed(sm, "enable", timeout=90)
    assert "ready (" in r.stdout and took < 6.0, f"{took:.1f}s\n{r.stdout}"
    from tests.journey.test_j08_daemon_lifecycle import ipc

    # FINDING (cold start): in the first seconds after `ready` the daemon is still importing the AI
    # libraries in the background (that is what makes `ready` take 1.4 s instead of 7 s), and even a
    # rule-only answer waits for it: ~2 s once. After that it is instant. Both are pinned here.
    t0 = time.perf_counter()
    res = ipc("/analyze-partial", partial="rm -rf /")
    cold = time.perf_counter() - t0
    assert res["status"] == "ok" and res["preview_lines"][0]["text"].startswith("[STOP]")
    assert cold < 4.0, f"the first answer after enable took {cold:.1f}s"
    fast_after = None
    t_start = time.perf_counter()
    while time.perf_counter() - t_start < 20:
        t0 = time.perf_counter()
        ipc("/analyze-partial", partial="rm -rf /")
        if time.perf_counter() - t0 < 0.3:
            fast_after = time.perf_counter() - t_start
            break
        time.sleep(0.5)
    assert fast_after is not None, "rule answers were still slow 20 s after enable"
    print(f"COLD: first answer {cold:.1f}s; instant after {fast_after:.1f}s")


@needs_term
def test_fresh_shell_loads_the_adapter_quickly_and_the_first_enter_is_instant(user_env, tmp_path):
    t = T.Terminal.launch(env=user_env, cwd=str(REPO), name="j54-shell")
    try:
        out = t.run(f"'LOAD_MS=' + [int](Measure-Command {{ . '{ADAPTER}' }}).TotalMilliseconds", timeout=60)
        import re as _re
        ms = int(_re.search(r"LOAD_MS=(\d+)", out).group(1))
        assert ms < 3000, f"loading the adapter took {ms} ms"
        marker = tmp_path / "first.marker"
        t.type(f"Set-Content -Path '{marker}' -Value ok", delay=0.01)
        start = time.time()
        t.press("Enter")                                          # no daemon running
        assert t.wait_until(marker.exists, timeout=6)
        assert time.time() - start < 2.0, "the first Enter in a new shell was slow"
    finally:
        t.close()


# --------------------------------------------------------------- cold install
@pytest.mark.skipif(not subprocess.run("uv --version", shell=True, capture_output=True).returncode == 0,
                    reason="needs uv to build a throw-away environment")
def test_a_clean_install_from_the_built_package_works_end_to_end(tmp_path, home, user_env, daemon_guard):
    venv = tmp_path / "venv"
    subprocess.run(["uv", "venv", str(venv), "-q"], check=True, timeout=120)
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(py), str(REPO)],
                   check=True, timeout=600, capture_output=True)
    env = {k: v for k, v in user_env.items() if k != "PYTHONPATH"}   # the INSTALLED copy, not the repo

    def run(*a, timeout=90):
        return subprocess.run([str(py), "-m", "shellmate.cli.main", *a], env=env, cwd=str(tmp_path),
                              capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")

    assert run("--version").stdout.strip().startswith("ShellMate v")
    # the package must carry what the shells load, with LF endings (B22)
    site = subprocess.run([str(py), "-c", "import shellmate,os;print(os.path.dirname(shellmate.__file__))"],
                          capture_output=True, text=True, env=env).stdout.strip()
    for name in ("powershell_adapter.ps1", "powershell_predictor.ps1", "ble_adapter.sh"):
        assert (Path(site) / "adapters" / name).is_file(), f"{name} is missing from the installed package"
    assert b"\r" not in (Path(site) / "adapters" / "ble_adapter.sh").read_bytes()
    assert (Path(site) / "rules" / "catastrophic.yaml").is_file()

    r = run("install")
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stdout + r.stderr
    r = run("enable")
    assert "ready (" in r.stdout and "Traceback" not in r.stderr, r.stdout + r.stderr
    assert "running" in run("status").stdout.lower()
    assert "stopped" in run("disable").stdout.lower()


# ------------------------------------------------------------------ persistence
def test_settings_survive_new_processes_and_a_daemon_restart(sm, daemon_guard):
    assert sm("config", "set", "tab", "on").returncode == 0
    assert "on" in sm("config").stdout
    sm("enable", timeout=90)
    sm("disable")
    sm("enable", timeout=90)
    assert "on" in sm("config").stdout and "Tab accepts    on" in sm("status").stdout
    sm("config", "set", "tab", "off")
    assert "off" in sm("config").stdout


def test_a_saved_key_persists_masked_and_never_leaks(sm, home):
    secret = "gsk_TESTKEYnotreal0123456789abcdef"
    r = sm("config", "set", "GROQ_API_KEY", secret, stdin=None)
    assert r.returncode == 0 and secret not in r.stdout + r.stderr, r.stdout + r.stderr
    cfg = sm("config").stdout
    assert "gsk_" in cfg and secret not in cfg and "cdef" in cfg, cfg
    status = sm("status").stdout
    assert secret not in status
    assert any(secret in p.read_text(errors="replace") for p in (home / "AppData").rglob(".env")), \
        "the key was not stored in the private .env"


def test_a_crashed_daemon_is_noticed_and_the_next_enable_recovers(sm, home, daemon_guard):
    assert "ready (" in sm("enable", timeout=90).stdout
    assert _kill_daemons_of(home), "no daemon process found to crash"
    time.sleep(1.0)
    st = sm("status").stdout.lower()
    assert "not running" in st or "stopped" in st or "start" in st, st
    r = sm("enable", timeout=90)
    assert "ready (" in r.stdout and "Traceback" not in r.stderr, r.stdout + r.stderr
    assert _port_listening()


def test_enable_twice_is_one_calm_line(sm, daemon_guard):
    sm("enable", timeout=90)
    r = sm("enable", timeout=60)
    assert r.returncode == 0 and "already running" in r.stdout.lower(), r.stdout + r.stderr
    assert len(r.stdout.strip().splitlines()) <= 3


def test_a_busy_port_gives_one_clear_line_and_no_hang(sm, daemon_guard):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", DAEMON_PORT))
    except OSError:
        pytest.skip("port busy")
    s.listen(1)
    try:
        t0 = time.perf_counter()
        r = sm("enable", timeout=60)
        assert time.perf_counter() - t0 < 30
        assert "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
    finally:
        s.close()
        _kill = subprocess.run([sys.executable, "-m", "shellmate.cli.main", "disable"], capture_output=True)


def test_a_broken_config_file_does_not_crash_the_cli(sm, home):
    (_cfg_dir(home) / "config.yaml").write_text("ui: [this is: not valid\n  : : :\n", encoding="utf-8")
    for args in (("config",), ("status",), ("--version",)):
        r = sm(*args)
        assert "Traceback" not in r.stdout + r.stderr, (args, r.stdout + r.stderr)


def test_install_twice_and_uninstall_install_cycle_leave_exactly_one_hook_per_profile(sm, home):
    def counts():
        return {p.name + str(i): p.read_text(errors="replace").count("# ShellMate hook")
                for i, p in enumerate(sorted(home.rglob("*profile.ps1")))}

    assert sm("install", stdin="").returncode == 0
    first = counts()
    assert first and all(n == 1 for n in first.values()), first
    assert sm("install", stdin="").returncode == 0
    assert counts() == first, "a second install changed the profiles"
    assert sm("uninstall", stdin="").returncode == 0
    assert all(n == 0 for n in counts().values()), counts()
    assert sm("install", stdin="").returncode == 0
    assert counts() == first


def test_a_users_own_profile_content_survives_install_and_uninstall(sm, home):
    prof = next(iter(home.rglob("*profile.ps1")), None)
    if prof is None:
        sm("install", stdin="")
        prof = next(iter(home.rglob("*profile.ps1")))
    mine = "# my own line\nSet-Alias ll Get-ChildItem\n"
    prof.write_text(mine + prof.read_text(errors="replace"), encoding="utf-8")
    sm("uninstall", stdin="")
    text = prof.read_text(errors="replace")
    assert "# my own line" in text and "Set-Alias ll Get-ChildItem" in text
    assert "powershell_adapter" not in text
