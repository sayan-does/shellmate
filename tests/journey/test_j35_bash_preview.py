"""Phase 5.2 step 3c: the ble.sh adapter prints/draws the same preview.

Live ble.sh is Linux-only and NOT RUN here. These tests source the adapter in bash with
ble.sh stubbed and check the logic and the exact bytes it emits."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.journey

REPO = Path(__file__).resolve().parents[2]
ADAPTER = REPO / "shellmate" / "adapters" / "ble_adapter.sh"
PKG = REPO / "shellmate"
BASH = shutil.which("bash")
needs_bash = pytest.mark.skipif(not BASH, reason="needs bash")

PRE = f"""
source '{ADAPTER.as_posix()}'
_SHELLMATE_ROOT='{PKG.as_posix()}'
python3() {{ python "$@"; }}
export PYTHONPATH='{REPO.as_posix()}'
"""


def run(script, extra_env=None):
    env = {"PATH": os.environ["PATH"], "HOME": str(REPO), "PYTHONIOENCODING": "utf-8", "COLUMNS": "100"}
    env.update(extra_env or {})
    r = subprocess.run([BASH, "-c", PRE + script], capture_output=True, text=True, env=env, timeout=90)
    return r


ESC = "\x1b"


@needs_bash
def test_instant_check_returns_preview_lines_for_a_catastrophic_command():
    r = run('out=$(sm_instant_check "rm -rf /"); echo "rc=$?"; echo "$out"')
    assert "rc=0" in r.stdout, r.stdout + r.stderr
    assert '"preview_lines"' in r.stdout and "[STOP] Deletes everything" in r.stdout, r.stdout


@needs_bash
def test_instant_check_is_quiet_for_a_harmless_command():
    r = run('out=$(sm_instant_check "ls -la"); echo "rc=$?"')
    assert "rc=1" in r.stdout, r.stdout + r.stderr


@needs_bash
def test_print_preview_colours_each_role_and_keeps_order():
    r = run('j=$(sm_instant_check "rm -rf /"); _shellmate_print_preview "$j"')
    out = r.stdout
    assert f"{ESC}[91m[STOP]" in out and f"{ESC}[90m" in out and f"{ESC}[92m" in out, repr(out)
    assert out.index("[STOP]") < out.index("Why:") < out.index("Try:") < out.index("Press Enter again only if you are sure.")


@needs_bash
def test_enter_gate_blocks_once_with_the_preview_then_lets_it_through():
    script = """
READLINE_LINE='rm -rf /'
ble/widget/shellmate-before-exec; echo "FIRST_RC=$?"
ble/widget/shellmate-before-exec; echo "SECOND_RC=$?"
"""
    r = run(script)
    first, _, second = r.stdout.partition("FIRST_RC=1")
    assert "FIRST_RC=1" in r.stdout, r.stdout + r.stderr
    assert "[STOP] Deletes everything" in first or "[STOP] Deletes everything" in r.stdout
    assert "SECOND_RC=0" in r.stdout, r.stdout
    assert "[STOP]" not in second, "the second Enter must not print the block again"


@needs_bash
def test_enter_gate_is_silent_for_a_harmless_command():
    r = run("READLINE_LINE='ls -la'\nble/widget/shellmate-before-exec; echo RC=$?")
    assert "RC=0" in r.stdout and "[STOP]" not in r.stdout, r.stdout


@needs_bash
def test_old_wording_is_gone_from_the_adapter():
    text = ADAPTER.read_text(encoding="utf-8")
    for old in ("Confirmation required. Type command again", "[Press Enter again to execute]"):
        assert old not in text, old


@needs_bash
def test_confirm_state_crosses_the_background_subshell_via_a_file(tmp_path):
    """B20 (bash): the async preview ran in `( ... ) &`, so setting a variable there never
    reached the shell that handles Enter. The gate must read a state FILE instead."""
    state = tmp_path / "confirm"
    script = f"""
_SHELLMATE_STATE_FILE='{state.as_posix()}'
( printf '%s' 'docker system prune -af' > "$_SHELLMATE_STATE_FILE" ) &
wait
READLINE_LINE='docker system prune'
ble/widget/shellmate-before-exec; echo "OTHER_RC=$?"
READLINE_LINE='docker system prune -af'
ble/widget/shellmate-before-exec; echo "FIRST_RC=$?"
ble/widget/shellmate-before-exec; echo "SECOND_RC=$?"
"""
    r = run(script)
    assert "OTHER_RC=0" in r.stdout, r.stdout + r.stderr
    assert "FIRST_RC=1" in r.stdout and "Press Enter again only if you are sure." in r.stdout, r.stdout
    assert "SECOND_RC=0" in r.stdout, r.stdout


@needs_bash
def test_draw_preview_emits_room_save_rows_at_column_one_restore(tmp_path):
    tty = tmp_path / "tty.bin"
    script = f"""
_SHELLMATE_TTY='{tty.as_posix()}'
j='{{"preview_lines":[{{"text":"[STOP] a","role":"caution"}},{{"text":"       Why: b","role":"dim"}},{{"text":"       Try: c","role":"suggestion"}}]}}'
_shellmate_draw_preview "$j"
"""
    r = run(script)
    assert r.returncode == 0, r.stderr
    out = tty.read_text(encoding="utf-8", errors="replace")
    assert out.startswith(f"{ESC}D{ESC}D{ESC}D{ESC}[3A{ESC}7"), repr(out[:30])   # room for 3 rows, back up, save
    for text in ("[STOP] a", "Why: b", "Try: c"):
        assert text in out
    assert out.count(f"{ESC}[1B{ESC}[1G{ESC}[2K") == 3, repr(out)                  # each row at column 1
    assert out.endswith(f"{ESC}8"), repr(out[-12:])


@needs_bash
def test_no_color_means_no_escape_codes_in_what_the_adapter_prints():
    """B32: the README promises plain text with NO_COLOR; the preview rows and the helper must obey it."""
    lines = '{"preview_lines":[{"text":"[STOP] x","role":"caution"},{"text":"  Why: y","role":"dim"},{"text":"  Try: z","role":"suggestion"}]}'
    script = f"_shellmate_print_preview '{lines}'; _shellmate_paint 91 'Press Enter again only if you are sure.'"
    plain = run(script, {"NO_COLOR": "1"})
    assert plain.returncode == 0, plain.stderr
    assert ESC not in plain.stdout, repr(plain.stdout)
    assert "[STOP] x" in plain.stdout and "Why: y" in plain.stdout and "Press Enter again only if you are sure." in plain.stdout
    coloured = run(script)
    assert ESC + "[91m" in coloured.stdout and ESC + "[92m" in coloured.stdout and ESC + "[90m" in coloured.stdout, repr(coloured.stdout)
