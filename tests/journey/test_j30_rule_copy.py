"""Phase 5.2 step 1: the words ShellMate says when it blocks something.

Shape and limits only (never exact wording): plain ASCII, one short sentence for what
happens, a Why (the lesson), and a Try (a safer command)."""

import pytest
import yaml
from pathlib import Path

from shellmate.rules.catastrophic_matcher import match_catastrophic

pytestmark = pytest.mark.journey

RULES = yaml.safe_load(
    (Path(__file__).resolve().parents[2] / "shellmate" / "rules" / "catastrophic.yaml").read_text(encoding="utf-8")
)
IDS = [r["id"] for r in RULES]


@pytest.mark.parametrize("rule", RULES, ids=IDS)
def test_every_rule_has_message_why_and_try(rule):
    for field in ("message", "why", "try"):
        assert str(rule.get(field, "")).strip(), f"{rule['id']}: missing '{field}'"


@pytest.mark.parametrize("rule", RULES, ids=IDS)
def test_rule_text_is_plain_ascii_and_short(rule):
    for field in ("message", "why", "try"):
        text = rule[field]
        assert text.isascii(), f"{rule['id']}.{field} has non-ASCII characters: {text!r}"
        assert len(text) <= 110, f"{rule['id']}.{field} is too long ({len(text)}): {text!r}"
    assert rule["message"].rstrip().endswith("."), f"{rule['id']}: message should be a sentence"
    assert not rule["message"].isupper() and "DANGER" not in rule["message"], "no shouting"
    assert "!" not in rule["message"] + rule["why"], "no exclamation marks"


@pytest.mark.parametrize("rule", RULES, ids=IDS)
def test_try_suggests_something_runnable_or_a_clear_alternative(rule):
    t = rule["try"].strip()
    assert t and not t.endswith("?"), f"{rule['id']}: 'try' should be an instruction or a command: {t!r}"


COMMANDS = {
    "rm_rf_root": "rm -rf /",
    "git_push_force": "git push --force origin main",
}


@pytest.mark.parametrize("rule_id,cmd", list(COMMANDS.items()))
def test_matcher_returns_the_teaching_fields(rule_id, cmd):
    res = match_catastrophic(cmd)
    assert res["matched"] and res["rule_id"] == rule_id, res
    assert res["message"] and res["why"] and res["try"], res
    assert res["message"].isascii() and res["why"].isascii() and res["try"].isascii()
