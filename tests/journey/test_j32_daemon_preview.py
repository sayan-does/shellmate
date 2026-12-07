"""Phase 5.2 step 3a: what the daemon sends adapters, with NO API key (a new user).

`preview_lines` = [{"text","role"}] laid out once in Python; `annotation` = the same block as
one string. Quiet when there is nothing to say (B11); no stacked badges (B12)."""

import pytest

from tests.journey.test_j08_daemon_lifecycle import ipc
from tests.journey.test_j16_analysis import daemon  # noqa: F401  (fixture)

pytestmark = pytest.mark.journey

ROLES = {"caution", "warning", "dim", "suggestion"}


def _texts(res):
    return [l["text"] for l in res["preview_lines"]]


def test_catastrophic_command_gets_the_stop_block_with_confirm_line(daemon):
    res = ipc("/analyze-partial", partial="rm -rf /")
    lines = res["preview_lines"]
    assert lines and lines[0]["text"].startswith("[STOP] "), lines
    # shape, not exact line count (long text may wrap): stop, then why (dim), then try (green), then confirm
    order = [l["role"] for l in lines]
    collapsed = [r for i, r in enumerate(order) if i == 0 or r != order[i - 1]]
    assert collapsed == ["caution", "dim", "suggestion", "caution"], order
    assert any("Why:" in t for t in _texts(res)) and any("Try:" in t for t in _texts(res))
    assert _texts(res)[-1].strip() == "Press Enter again only if you are sure."
    assert res["annotation"] == "\n".join(_texts(res))
    assert all(l["role"] in ROLES for l in lines)


def test_width_is_respected_and_narrow_drops_why(daemon):
    res = ipc("/analyze-partial", partial="rm -rf /", width=50)
    assert all(len(t) <= 50 for t in _texts(res)), _texts(res)
    assert not any("Why:" in t for t in _texts(res)), "narrow layout keeps Why"
    wide = ipc("/analyze-partial", partial="rm -rf /", width=120)
    assert any("Why:" in t for t in _texts(wide))


def test_b11_a_harmless_command_is_silent_without_an_api_key(daemon):
    res = ipc("/analyze-partial", partial="ls -la")
    assert res["preview_lines"] == [], res["preview_lines"]
    assert res["annotation"] == "", f"noise on a harmless command: {res['annotation']!r}"


def test_b10_an_unanalysed_destructive_command_is_never_rated_low(daemon):
    res = ipc("/analyze-partial", partial="docker system prune -af")
    assert res["severity"] not in ("LOW", "SAFE"), res["severity"]
    assert res["preview_lines"] == [], "with no verdict and no rule the daemon stays quiet"


def test_b12_no_stacked_badges_or_workflow_jargon(daemon):
    res = ipc("/analyze-partial", partial="rm -rf ./build")
    blob = res["annotation"] + " ".join(_texts(res))
    for banned in ("[BROKEN]", "[DEV]", "[IRREVERSIBLE]", "broken workflow", "[PROD]", "[ESCALATION]"):
        assert banned not in blob, f"{banned!r} in {blob!r}"
    assert res["preview_lines"] and res["preview_lines"][0]["text"].startswith(("[STOP]", "[CAREFUL]")), res["preview_lines"]


def test_force_push_block_text_matches_the_rule_copy(daemon):
    res = ipc("/analyze-partial", partial="git push --force origin main")
    t = _texts(res)
    assert t[0].startswith("[STOP]") and "history" in t[0].lower()
    assert any("force-with-lease" in x for x in t)
