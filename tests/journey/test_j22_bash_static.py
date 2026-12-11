"""J22/J23 (Linux-only live): the ble.sh adapter can't run with ble.sh on this Windows
machine, so check it as far as possible without: syntax, the setting reader, and the
Tab widget's decision logic with ble.sh/python stubbed. Live key handling stays 'not run'."""

import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.journey

REPO = Path(__file__).resolve().parents[2]
ADAPTER = REPO / "shellmate" / "adapters" / "ble_adapter.sh"
BASH = shutil.which("bash")
needs_bash = pytest.mark.skipif(not BASH, reason="needs bash")


def _bash(script: str, cfg_home: Path | None = None) -> str:
    env = {"PATH": __import__("os").environ["PATH"], "HOME": str(cfg_home or REPO)}
    if cfg_home is not None:
        env["XDG_CONFIG_HOME"] = str(cfg_home)
    r = subprocess.run([BASH, "-c", script], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0, f"stderr: {r.stderr}\nstdout: {r.stdout}"
    return r.stdout.strip()


def _cfg(tmp_path, body):
    d = tmp_path / "shellmate"
    d.mkdir()
    if body is not None:
        (d / "config.yaml").write_text(body, encoding="utf-8")
    return tmp_path


def _src() -> str:
    return f"source '{ADAPTER.as_posix()}'"


@needs_bash
def test_adapter_is_valid_bash():
    r = subprocess.run([BASH, "-n", str(ADAPTER)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@needs_bash
@pytest.mark.parametrize("body,expected", [
    (None, "off"),                                       # no config file at all
    ("ui:\n  tab_autocomplete: false\n", "off"),
    ("ui:\n  tab_autocomplete: true\n", "on"),
    ("other: 1\nui:\n    tab_autocomplete: true   \n", "on"),
])
def test_setting_reader(tmp_path, body, expected):
    home = _cfg(tmp_path, body)
    out = _bash(f"{_src()}; if _shellmate_tab_enabled; then echo on; else echo off; fi", home)
    assert out.splitlines()[-1] == expected


_STUBS = """
READLINE_LINE='git pu'; READLINE_POINT=6
ble/widget/complete() { echo NATIVE-TAB; }
_shellmate_resolve_root() { echo /fake/root; }
python3() { if [[ "$1" == *ps_client.py ]]; then echo IGNORED; else echo 'git push'; fi; }
ble/widget/insert-string() { READLINE_LINE="$READLINE_LINE$1"; }
_shellmate_show_consequence_async() { echo "CONSEQUENCE:$1"; }
_shellmate_clear_annotation() { :; }
"""


@needs_bash
def test_tab_off_is_the_native_completion_and_never_calls_python(tmp_path):
    home = _cfg(tmp_path, None)
    script = "\n".join([_src(), _STUBS, "python3() { echo SHELLMATE-RAN; }", "ble/widget/shellmate-complete", 'echo "LINE=$READLINE_LINE"'])
    out = _bash(script, home)
    assert "NATIVE-TAB" in out and "SHELLMATE-RAN" not in out, out
    assert "LINE=git pu" in out, "buffer must be untouched when the setting is off"


@needs_bash
def test_tab_on_accepts_the_suggestion_in_one_press(tmp_path):
    """One Tab accepts (like PowerShell): the missing part is inserted and the preview is asked for."""
    home = _cfg(tmp_path, "ui:\n  tab_autocomplete: true\n")
    script = "\n".join([
        _src(), _STUBS,
        "ble/widget/shellmate-complete",
        'echo "LINE=$READLINE_LINE"',
        'echo "STATE=$_SHELLMATE_TAB_STATE"',
    ])
    out = _bash(script, home)
    assert "LINE=git push" in out and "CONSEQUENCE:git push" in out, out
    assert "STATE=consequence_shown" in out, out


@needs_bash
def test_tab_on_without_a_suggestion_falls_back_to_native(tmp_path):
    home = _cfg(tmp_path, "ui:\n  tab_autocomplete: true\n")
    script = "\n".join([_src(), _STUBS, "python3() { :; }", "ble/widget/shellmate-complete", 'echo "LINE=$READLINE_LINE"'])
    out = _bash(script, home)
    assert "NATIVE-TAB" in out, out
    assert "LINE=git pu" in out


@needs_bash
@pytest.mark.parametrize("name", ["bash_adapter.sh", "zsh_adapter.zsh"])
def test_j23_legacy_adapters_point_at_a_real_command(name):
    text = (REPO / "shellmate" / "adapters" / name).read_text(encoding="utf-8")
    assert "sm install" in text and "migrate-to-autocomplete" not in text
