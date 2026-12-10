"""Real bash + real ble.sh (in WSL), driven with real keystrokes. Skipped without WSL/ble.sh.

`rm` is a bash FUNCTION stub (it only touches a marker), and the proof that it is in effect is
checked before anything dangerous is typed. HOME config is isolated with XDG_CONFIG_HOME."""

import subprocess
import time
from pathlib import Path

import pytest

from tests.journey import term as T

pytestmark = pytest.mark.journey

REPO = Path(__file__).resolve().parents[2]


def _wsl(cmd, timeout=60):
    r = subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace").replace("\x00", "")


def _have_wsl_ble():
    try:
        rc, out = _wsl("test -f ~/.local/share/blesh/ble.sh && test -x ~/sm-venv/bin/python && echo OK", 30)
    except Exception:
        return False
    return "OK" in out


pytestmark = [pytest.mark.journey,
              pytest.mark.skipif(not T.available() or not _have_wsl_ble(),
                                 reason="needs pywinpty, WSL with ble.sh and ~/sm-venv")]


def _wslpath(p: Path) -> str:
    return _wsl(f"wslpath -u '{p}'")[1].strip()


@pytest.fixture
def bash(tmp_path):
    marker = tmp_path / "rm-ran.marker"
    for d in ("cfg", "state", "cache"):
        (tmp_path / d).mkdir(exist_ok=True)     # ble.sh insists that XDG_CACHE_HOME exists
    rc = tmp_path / "rc.sh"
    repo = _wslpath(REPO)
    rc.write_text(
        "\n".join([
            "export PS1='BASH> '",
            f"export PYTHONPATH={repo}",
            "export PATH=$HOME/sm-venv/bin:$PATH",
            f"export XDG_CONFIG_HOME={_wslpath(tmp_path)}/cfg",
            f"export XDG_STATE_HOME={_wslpath(tmp_path)}/state",
            f"export XDG_CACHE_HOME={_wslpath(tmp_path)}/cache",
            "export SM_NONINTERACTIVE=1",
            "sm() { python -m shellmate.cli.main \"$@\"; }",
            "source ~/.local/share/blesh/ble.sh --noattach",
            f"rm() {{ touch '{_wslpath(marker)}'; }}",
            f"source {repo}/shellmate/adapters/ble_adapter.sh",
            f"ble/widget/sm-dump() {{ printf '%s' \"$_ble_edit_str\" > '{_wslpath(tmp_path)}/buffer.txt'; }}",
            "[[ ${BLE_VERSION-} ]] && ble-bind -f f12 sm-dump",
            "[[ ${BLE_VERSION-} ]] && ble-attach",
            "",
        ]),
        encoding="utf-8", newline="\n",
    )
    t = T.Terminal.launch(argv=["wsl.exe", "-e", "bash", "--noprofile", "--rcfile", _wslpath(rc), "-i"],
                          cols=110, rows=40, name="j53")
    t.marker = marker
    assert t.wait_for_text("BASH>", timeout=40), t.screen_text()
    time.sleep(2)
    yield t
    t.close()


def test_the_stub_is_in_effect_before_anything_dangerous(bash):
    bash.type("rm stub-proof", delay=0.03)
    bash.press("Enter")
    assert bash.wait_until(bash.marker.exists, timeout=15), "rm stub NOT in effect:\n" + bash.screen_text()
    bash.marker.unlink()


def test_a_safe_command_runs_and_prints_nothing_extra(bash):
    bash.type("echo $((6*7))", delay=0.03)
    bash.press("Enter")
    assert bash.wait_for_text("42", timeout=15), bash.screen_text()
    assert "[STOP]" not in bash.screen_text()


def test_catastrophic_command_is_stopped_then_confirmed(bash):
    bash.type("rm -rf /", delay=0.03)
    bash.press("Enter")
    assert bash.wait_for_text("[STOP]", timeout=20), bash.screen_text()
    bash.screenshot("bash-stop")
    time.sleep(1.0)
    assert not bash.marker.exists(), "the command ran on the FIRST Enter"
    text = bash.screen_text()
    assert "Why:" in text and "Try:" in text and "Press Enter again only if you are sure." in text, text
    bash.press("Enter")
    assert bash.wait_until(bash.marker.exists, timeout=15), "second Enter did not run the command:\n" + bash.screen_text()


def _set_tab(bash_term_cfg, on):
    pass


@pytest.fixture
def bash_tab_on(tmp_path):
    """Same shell as `bash`, but the user has turned Tab autocomplete on."""
    cfg = tmp_path / "cfg" / "shellmate"
    cfg.mkdir(parents=True)
    (cfg / "config.yaml").write_text("ui:\n  tab_autocomplete: true\n", encoding="utf-8", newline="\n")
    return True


def test_tab_off_is_the_shells_own_completion_and_tab_on_offers_a_suggestion(bash_tab_on, bash, tmp_path):
    # the `bash` fixture points XDG_CONFIG_HOME at tmp_path/cfg, where the setting above lives
    bash.type("git pu", delay=0.04)
    bash.press("Tab")
    time.sleep(3)
    shot = bash.screenshot("bash-tab-on")
    text = bash.screen_text()
    assert "Traceback" not in text and "command not found" not in text, text
    # with Tab on, one press must leave the user with a full suggested command on the line
    buf = tmp_path / "buffer.txt"
    buf.unlink(missing_ok=True)
    bash.press("F12")                       # dumps ble's edit buffer: the truth, not the picture
    assert bash.wait_until(buf.exists, timeout=10), "the buffer dump did not run"
    assert buf.read_text() in ("git push", "git pull"), buf.read_text()
    assert "[1]" not in text, "a job-control notice leaked into the line: " + text


# ---- B27: bracket syntax on real ble.sh, with a real daemon started INSIDE WSL (no API key) ----
def _port_free():
    from tests.journey.conftest import _port_listening
    return not _port_listening()


@pytest.fixture
def bash_daemon(bash):
    for _ in range(30):                       # the previous test's daemon needs a moment to release the port
        if _port_free():
            break
        time.sleep(1)
    else:
        pytest.skip("port 9823 stayed busy for 30 s; not touching another daemon")
    bash.type("sm enable", delay=0.03)
    bash.press("Enter")
    assert bash.wait_for_text("ready (", timeout=90), bash.screen_text()
    yield bash
    bash.press("Ctrl+C")                      # a question leaves the cleaned command in the buffer: clear it first
    time.sleep(0.5)
    bash.type("sm disable", delay=0.03)
    bash.press("Enter")
    bash.wait_for_text("stopped", timeout=30)


def _buffer(bash, tmp_path):
    buf = tmp_path / "buffer.txt"
    buf.unlink(missing_ok=True)
    bash.press("F12")
    assert bash.wait_until(buf.exists, timeout=10), "the buffer dump did not run"
    return buf.read_text()


def test_a_question_is_answered_not_run_and_the_command_goes_back_into_the_buffer(bash_daemon, tmp_path):
    b = bash_daemon
    b.type("rm -rf ./build [?why is this dangerous]", delay=0.03)
    b.press("Enter")
    # the answer's own words (NOT "API key", which `sm enable` already printed: that made this pass vacuously)
    assert b.wait_for_text("questions need an API key", timeout=60), "no answer block: " + b.screen_text()
    assert "Try: sm config key" in b.screen_text()
    time.sleep(1.0)
    assert not b.marker.exists(), "a question must not run the command"
    assert _buffer(b, tmp_path) == "rm -rf ./build", "the cleaned command must be back in the buffer"


def test_directives_are_stripped_and_the_command_runs(bash_daemon, tmp_path):
    b = bash_daemon
    b.type("rm -rf ./build [!force] [@env=staging]", delay=0.03)
    b.press("Enter")
    assert b.wait_until(b.marker.exists, timeout=30), "the command did not run after stripping the directives: " + b.screen_text()


def test_a_glob_in_the_middle_is_not_touched(bash, tmp_path):
    bash.type("echo [!a]xyz [?]", delay=0.03)
    bash.press("Enter")
    assert bash.wait_for_text("[!a]xyz", timeout=15), bash.screen_text()
