"""Phase 5.2 step 2: the one formatter for 'what happens / why / try'."""

import re

import pytest
import yaml
from pathlib import Path

from shellmate.ui.annotations import format_preview

pytestmark = pytest.mark.journey

ESC = "\x1b"
RULES = yaml.safe_load(
    (Path(__file__).resolve().parents[2] / "shellmate" / "rules" / "catastrophic.yaml").read_text(encoding="utf-8")
)


@pytest.fixture(autouse=True)
def _colour_env(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)


@pytest.mark.parametrize("sev", ["CRITICAL", "HIGH", "blocking"])
def test_dangerous_severities_are_labelled_stop(sev):
    out = format_preview(sev, "Deletes everything.", "No undo.", "Use -i.")
    assert out.splitlines()[0].startswith("[STOP] Deletes everything.")


@pytest.mark.parametrize("sev", ["MEDIUM", "warning"])
def test_medium_is_careful(sev):
    assert format_preview(sev, "Replaces the branch.").startswith("[CAREFUL] Replaces the branch.")


@pytest.mark.parametrize("sev", ["SAFE", "LOW", "info", "safe"])
def test_safe_commands_say_nothing(sev):
    assert format_preview(sev, "Lists files.", "Read only.", "n/a") == ""


def test_unknown_severity_errs_on_the_side_of_caution():
    assert format_preview("???", "Does something.").startswith("[CAREFUL]")


def test_nothing_to_say_means_no_output():
    assert format_preview("CRITICAL", "") == ""


def test_three_lines_aligned_under_the_text():
    lines = format_preview("CRITICAL", "Deletes everything.", "No undo.", "Use -i.").splitlines()
    assert lines == [
        "[STOP] Deletes everything.",
        "       Why: No undo.",
        "       Try: Use -i.",
    ]


def test_missing_why_or_try_is_simply_omitted():
    out = format_preview("HIGH", "Deletes.", "", "Use -i.")
    assert "Why:" not in out and "Try: Use -i." in out
    out = format_preview("HIGH", "Deletes.", "No undo.", "")
    assert "Try:" not in out and "Why: No undo." in out


@pytest.mark.parametrize("width", [80, 100, 120])
def test_lines_never_exceed_the_width_and_wrap_with_a_hanging_indent(width):
    long = "word " * 60
    out = format_preview("CRITICAL", long, long, long, width=width)
    for line in out.splitlines():
        assert len(line) <= width, (width, len(line), line)
    cont = [l for l in out.splitlines() if not l.lstrip().startswith(("[STOP]", "Why:", "Try:"))]
    assert cont and all(l.startswith(" " * 7) for l in cont), "continuation lines must stay under the text"


def test_narrow_terminal_drops_the_why_line():
    out = format_preview("CRITICAL", "Deletes everything.", "No undo.", "Use -i.", width=50)
    assert "Why:" not in out and "Try: Use -i." in out
    assert all(len(l) <= 50 for l in out.splitlines())


def test_plain_text_has_no_escape_codes():
    assert ESC not in format_preview("CRITICAL", "Deletes.", "No undo.", "Use -i.", color=False)


def test_colour_roles_red_yellow_green_and_dim():
    stop = format_preview("CRITICAL", "Deletes.", "No undo.", "Use -i.", color=True)
    assert f"{ESC}[91m" in stop and f"{ESC}[92m" in stop and f"{ESC}[90m" in stop, stop
    careful = format_preview("MEDIUM", "Replaces.", color=True)
    assert f"{ESC}[93m" in careful
    stripped = re.sub(r"\x1b\[[0-9;]*m", "", stop)
    assert stripped == format_preview("CRITICAL", "Deletes.", "No undo.", "Use -i.", color=False)


def test_no_color_environment_variable_wins(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert ESC not in format_preview("CRITICAL", "Deletes.", "No undo.", "Use -i.", color=True)


@pytest.mark.parametrize("rule", RULES, ids=[r["id"] for r in RULES])
def test_every_real_rule_renders_in_a_compact_ascii_block(rule):
    out = format_preview("CRITICAL", rule["message"], rule["why"], rule["try"], width=80)
    assert out.isascii()
    assert 3 <= len(out.splitlines()) <= 6, out
    assert all(len(l) <= 80 for l in out.splitlines())


# --- structured lines (what the daemon sends to adapters) ---------------------------------
from shellmate.ui.annotations import format_preview_lines  # noqa: E402


def test_lines_carry_a_colour_role_each_and_plain_text():
    lines = format_preview_lines("CRITICAL", "Deletes.", "No undo.", "Use -i.")
    assert [l["role"] for l in lines] == ["caution", "dim", "suggestion"]
    assert [l["text"] for l in lines] == ["[STOP] Deletes.", "       Why: No undo.", "       Try: Use -i."]
    assert all(ESC not in l["text"] for l in lines)


def test_careful_lines_use_the_warning_role():
    assert format_preview_lines("MEDIUM", "Replaces.")[0]["role"] == "warning"


def test_safe_or_empty_gives_no_lines():
    assert format_preview_lines("LOW", "Lists files.") == []
    assert format_preview_lines("CRITICAL", "") == []


def test_confirm_line_is_added_for_a_blocking_preview():
    lines = format_preview_lines("CRITICAL", "Deletes.", "No undo.", "Use -i.", confirm=True)
    assert lines[-1]["text"].strip() == "Press Enter again only if you are sure."
    assert lines[-1]["role"] == "caution"
    assert format_preview("CRITICAL", "Deletes.", "No undo.", "Use -i.", confirm=True).endswith("sure.")


def test_format_preview_is_just_the_lines_joined():
    kw = dict(what="Deletes.", why="No undo.", try_="Use -i.")
    lines = format_preview_lines("HIGH", kw["what"], kw["why"], kw["try_"])
    assert format_preview("HIGH", kw["what"], kw["why"], kw["try_"]) == "\n".join(l["text"] for l in lines)
