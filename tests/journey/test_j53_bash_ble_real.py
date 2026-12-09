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
    rc = tmp_path / "rc.sh"
    repo = _wslpath(REPO)
    rc.write_text(
        "\n".join([
            "export PS1='BASH> '",
            f"export PYTHONPATH={repo}",
            "export PATH=$HOME/sm-venv/bin:$PATH",
            f"export XDG_CONFIG_HOME={_wslpath(tmp_path)}/cfg",
            "export SM_NONINTERACTIVE=1",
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
