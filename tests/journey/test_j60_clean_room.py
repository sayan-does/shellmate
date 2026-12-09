"""CLEAN ROOM: the whole journey from nothing, the way a brand-new user meets it.

Nothing is shared with the developer's machine: the package is a freshly BUILT wheel installed
into a brand-new virtual environment, HOME/APPDATA/LOCALAPPDATA are empty, PATH holds only the
venv, PowerShell and Windows itself (so no global Python, no stale `shellmate`, no repo checkout,
no PYTHONPATH), and no setting or key exists. Then the README is followed with real keystrokes
in real terminals. Two ways to install are covered:

  A. `pip install` into the Python the user's shell runs (activated venv)
  B. a pipx/uv-tool style install: `sm` lives in its own isolated environment, while the plain
     `python` on PATH has NOTHING installed (this is how many people install CLI tools)

`rm` is always stubbed (proved before use). Takes a few minutes: it builds and installs for real."""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.conftest import DAEMON_PORT, _kill_daemons_of, _port_listening
from tests.journey.flows import install_rm_stub

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(
        not T.available() or not T.find_pwsh() or not shutil.which("uv"),
        reason="needs pywinpty, pyte, pwsh and uv",
    ),
]

REPO = Path(__file__).resolve().parents[2]
WIN = os.name == "nt"
BIN = "Scripts" if WIN else "bin"
EXE = ".exe" if WIN else ""


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    r = _run(["uv", "build", "--wheel", "--out-dir", str(out), str(REPO)], timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    whl = next(out.glob("*.whl"))
    return whl


def _venv(path, *packages):
    assert _run(["uv", "venv", str(path), "-q"], timeout=180).returncode == 0
    py = path / BIN / f"python{EXE}"
    if packages:
        r = _run(["uv", "pip", "install", "-q", "--python", str(py), *map(str, packages)], timeout=900)
        assert r.returncode == 0, r.stdout + r.stderr
    return py


def _clean_env(root: Path, path_dirs):
    """An environment with nothing of the developer's in it."""
    home = root / "New User"          # a space on purpose: very common on Windows
    for sub in ("AppData/Roaming", "AppData/Local", "Documents"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    system_dirs = [Path(sysroot) / "System32", Path(sysroot)] if WIN else [Path("/usr/bin"), Path("/bin")]
    pwsh_dir = str(Path(T.find_pwsh()).parent)
    env = {
        "PATH": os.pathsep.join([*map(str, path_dirs), pwsh_dir, *map(str, system_dirs)]),
        "SystemRoot": sysroot, "windir": sysroot,
        "COMSPEC": os.environ.get("COMSPEC", ""), "PATHEXT": os.environ.get("PATHEXT", ""),
        "TEMP": str(root / "tmp"), "TMP": str(root / "tmp"),
        "USERPROFILE": str(home), "HOME": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"), "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "PROGRAMFILES": os.environ.get("PROGRAMFILES", ""), "ProgramData": os.environ.get("ProgramData", ""),
        "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1",
    }
    (root / "tmp").mkdir(exist_ok=True)
    return home, env


@pytest.fixture(scope="module")
def env_a(wheel, tmp_path_factory):
    """A: pip install into the Python that the shell runs."""
    root = tmp_path_factory.mktemp("clean-a")
    _venv(root / "venv", wheel)
    home, env = _clean_env(root, [root / "venv" / BIN])
    return home, env


@pytest.fixture(scope="module")
def env_b(wheel, tmp_path_factory):
    """B: `sm` in its own isolated environment (shim dir on PATH); `python` on PATH is bare."""
    root = tmp_path_factory.mktemp("clean-b")
    _venv(root / "tool", wheel)
    shims = root / "shims"
    shims.mkdir()
    for name in ("sm", "shellmate"):
        src = root / "tool" / BIN / f"{name}{EXE}"
        if src.exists():
            shutil.copy2(src, shims / src.name)
    _venv(root / "bare")                                   # the user's plain python: nothing in it
    home, env = _clean_env(root, [shims, root / "bare" / BIN])
    return home, env


def _term(env, name, profile=False, settle=4.0):
    return T.Terminal.launch(env=env, cwd=str(env["USERPROFILE"]), name=name, load_profile=profile, settle=settle)


def _profile_has_hook(home):
    return any("# ShellMate hook" in p.read_text(errors="replace") for p in home.rglob("*profile.ps1"))


@pytest.fixture
def guard(request):
    if _port_listening():
        pytest.skip("port 9823 busy (a real ShellMate daemon?); not touching it")
    yield
    for fx in ("env_a", "env_b"):
        if fx in request.fixturenames:
            home, env = request.getfixturevalue(fx)
            _run(["sm", "disable"], env=env, timeout=60)
            _kill_daemons_of(home)
    time.sleep(0.5)
    assert not _port_listening(), "a daemon leaked from the clean-room run"


def _journey(env, home, tag, timings):
    """README: install -> new window -> enable -> danger stopped -> confirm -> disable -> uninstall."""
    # 1. the command exists on PATH and answers quickly
    t = _term(env, f"{tag}-1")
    try:
        t0 = time.time()
        out = t.run("sm --version", timeout=60)
        timings["sm --version"] = time.time() - t0
        assert "ShellMate v" in out.replace("sm --version", ""), out

        # 2. `sm install`: the prompts a new user sees; skip the key, keep Tab off
        t.paste("sm install")
        t.press("Enter")
        assert t.wait_for_text("Add an API key now?", timeout=60), t.screen_text()
        t.press("Enter")
        assert t.wait_for_text("accept ShellMate suggestions", timeout=30), t.screen_text()
        t.press("Enter")
        t.wait_for_idle(1.0, timeout=30)
        assert "Traceback" not in t.screen_text(), t.screen_text()
        assert _profile_has_hook(home), "install did not add the hook to any profile"
    finally:
        t.close()

    # 3. a NEW window, as the install message says: the profile loads the hook by itself
    t = _term(env, f"{tag}-2", profile=True, settle=6.0)
    try:
        time.sleep(3)
        out = t.run("(Get-Command Invoke-ShellMateInstantCheck -ErrorAction SilentlyContinue).Name", timeout=30)
        assert "Invoke-ShellMateInstantCheck" in out.replace("(Get-Command", ""), (
            "a fresh window did not load ShellMate:\n" + t.screen_text())
        low = t.screen_text().lower()
        assert not any(w in low for w in ("exception", "not recognized", "cannot find", "parsererror")), t.screen_text()

        # 4. sm enable
        t0 = time.time()
        out = t.run("sm enable", timeout=120)
        timings["sm enable"] = time.time() - t0
        assert "ready (" in out, out

        # 5. a safe command is silent; a dangerous one is stopped, explained, then confirmed
        ran = Path(env["TEMP"]) / f"{tag}-rm.marker"
        install_rm_stub(t, ran)
        t.type("Write-Output 'hello from a safe command'", delay=0.01)
        t.press("Enter")
        assert t.wait_for_text("hello from a safe command", timeout=15)
        assert "[STOP]" not in t.screen_text()

        t.type("rm -rf /", delay=0.02)
        t.press("Enter")
        assert t.wait_for_text("[STOP]", timeout=20), "danger was NOT stopped on a clean install:\n" + t.screen_text()
        time.sleep(0.8)
        assert not ran.exists(), "the dangerous command ran on the first Enter"
        text = t.screen_text()
        assert "Why:" in text and "Try:" in text and "Press Enter again only if you are sure." in text, text
        t.press("Enter")
        assert t.wait_until(ran.exists, timeout=10), "the second Enter did not run the command"
        t.screenshot(f"{tag}-journey")

        # 6. Tab on: the user turns the feature on and the first Tab works (first compile of the predictor)
        t.run("sm config set tab on", timeout=60)
        t.type("git pu", delay=0.05)
        assert t.wait_until(lambda: any("git push" in l or "git pull" in l for l in t.lines()), timeout=20), (
            "no ghost-text suggestion in a clean environment:\n" + t.screen_text())
        t.press("Ctrl+C")

        # 7. turn it off and remove it
        out = t.run("sm disable", timeout=60)
        assert "stopped" in out.lower(), out
    finally:
        t.close()

    t = _term(env, f"{tag}-3")
    try:
        t.run("sm uninstall", timeout=60)
        assert not _profile_has_hook(home), "uninstall left the hook behind"
        assert "Traceback" not in t.screen_text()
    finally:
        t.close()


def test_clean_room_a_pip_install_in_the_shells_python(env_a, guard):
    home, env = env_a
    timings = {}
    _journey(env, home, "A", timings)
    print("CLEAN-ROOM A timings:", {k: round(v, 1) for k, v in timings.items()})


def test_clean_room_b_isolated_tool_install_with_a_bare_system_python(env_b, guard):
    """The `python` the shell finds has no ShellMate and no PyYAML. Protection must still work."""
    home, env = env_b
    timings = {}
    _journey(env, home, "B", timings)
    print("CLEAN-ROOM B timings:", {k: round(v, 1) for k, v in timings.items()})


def test_clean_room_b_danger_is_stopped_even_when_the_daemon_is_not_running(env_b, guard):
    """The local rules are the instant tier and must not depend on the daemon OR on what the
    shell's own `python` happens to have installed."""
    home, env = env_b
    t = _term(env, "B-nodaemon-1")
    try:
        t.paste("sm install")
        t.press("Enter")
        assert t.wait_for_text("Add an API key now?", timeout=60), t.screen_text()
        t.press("Enter")
        assert t.wait_for_text("accept ShellMate suggestions", timeout=30), t.screen_text()
        t.press("Enter")
        t.wait_for_idle(1.0, timeout=30)
    finally:
        t.close()
    t = _term(env, "B-nodaemon-2", profile=True, settle=6.0)
    try:
        time.sleep(3)
        ran = Path(env["TEMP"]) / "B-nodaemon-rm.marker"
        install_rm_stub(t, ran)
        assert not _port_listening()                      # no daemon on purpose
        t.type("rm -rf /", delay=0.02)
        t.press("Enter")
        stopped = t.wait_for_text("[STOP]", timeout=20)
        time.sleep(0.8)
        assert stopped and not ran.exists(), "no protection without the daemon on an isolated install:\n" + t.screen_text()
    finally:
        t.close()


# ---------------------------------------------------------------- Linux/WSL clean room (bash + ble.sh)
def _wsl(script, timeout=600):
    r = subprocess.run(["wsl", "-e", "bash", "-lc", script], capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").replace("\x00", "")


def _have_wsl():
    try:
        rc, out = _wsl("command -v uv curl xz tar >/dev/null && echo OK", 30)
    except Exception:
        return False
    return "OK" in out


@pytest.mark.skipif(not _have_wsl(), reason="needs WSL with uv, curl, xz, tar")
def test_clean_room_linux_bash_with_a_freshly_installed_ble_sh(wheel, tmp_path, guard):
    """A new Linux user: empty HOME, ble.sh downloaded from its release page, ShellMate from the
    built wheel in a new venv, then the README with real keystrokes in a real bash."""
    wheel_wsl = _wsl(f"wslpath -u '{wheel}'", 30)[1].strip()
    marker_win = tmp_path / "rm-ran.marker"
    marker_wsl = _wsl(f"wslpath -u '{marker_win}'", 30)[1].strip()
    rc, out = _wsl(f"""
set -e
CR=$(mktemp -d /tmp/sm-clean.XXXXXX); echo CR=$CR
mkdir -p $CR/home; export HOME=$CR/home; cd $CR
uv venv venv -q
uv pip install -q --python venv/bin/python '{wheel_wsl}'
curl -fsSL https://github.com/akinomyoga/ble.sh/releases/download/nightly/ble-nightly.tar.xz | tar xJf -
bash ble-nightly/ble.sh --install $HOME/.local/share >/dev/null 2>&1
test -f $HOME/.local/share/blesh/ble.sh
printf 'source ~/.local/share/blesh/ble.sh --noattach\n' > $HOME/.bashrc
echo BUILT
""", timeout=900)
    assert "BUILT" in out, out[-1500:]
    cr = re.search(r"CR=(\S+)", out).group(1)
    try:
        base = f"export HOME={cr}/home; export PATH={cr}/venv/bin:/usr/bin:/bin; unset PYTHONPATH; cd $HOME"
        # install, exactly as the README says (no prompts here: a script, not a person)
        rc, out = _wsl(f"{base}; SM_NONINTERACTIVE=1 sm install </dev/null; "
                       "printf '[[ ${BLE_VERSION-} ]] && ble-attach\n' >> $HOME/.bashrc; "
                       "grep -c 'ShellMate hook' $HOME/.bashrc", timeout=120)
        assert "Hook added" in out and out.strip().splitlines()[-1].strip() == "1", out
        t = T.Terminal.launch(argv=["wsl.exe", "-e", "env", f"HOME={cr}/home", f"PATH={cr}/venv/bin:/usr/bin:/bin",
                                    "bash", "-i"], cols=110, rows=40, name="clean-linux")
        try:
            assert t.wait_for_text("$", timeout=40), t.screen_text()
            time.sleep(3)
            t.type("sm --version", delay=0.03); t.press("Enter")
            assert t.wait_for_text("ShellMate v", timeout=30), t.screen_text()
            t.type("sm enable", delay=0.03); t.press("Enter")
            assert t.wait_for_text("ready (", timeout=90), t.screen_text()
            t.type(f"rm() {{ touch '{marker_wsl}'; }}", delay=0.02); t.press("Enter")
            time.sleep(1)
            t.type("rm stub-proof", delay=0.03); t.press("Enter")
            assert t.wait_until(marker_win.exists, timeout=15), "rm stub NOT in effect"
            marker_win.unlink()
            t.type("rm -rf /", delay=0.03); t.press("Enter")
            assert t.wait_for_text("[STOP]", timeout=30), "no protection in a clean Linux install:\n" + t.screen_text()
            time.sleep(1)
            assert not marker_win.exists(), "ran on the first Enter"
            t.press("Enter")
            assert t.wait_until(marker_win.exists, timeout=15), "second Enter did not run it"
            t.type("sm disable", delay=0.03); t.press("Enter")
            assert t.wait_for_text("stopped", timeout=30), t.screen_text()
        finally:
            t.close()
    finally:
        _wsl(f"{base}; sm disable >/dev/null 2>&1; pkill -u $(id -u) -f 'shellmate.*daemon' 2>/dev/null; rm -rf {cr}", 60)
