"""J16/J17/J19/B10: what the daemon tells the adapter about a command, with NO API key
(the state of a brand-new user). Real daemon, real socket, same calls as the adapter."""

import pytest

from tests.journey.test_j08_daemon_lifecycle import ipc

pytestmark = pytest.mark.journey


@pytest.fixture
def daemon(sm, daemon_guard):
    r = sm("enable", timeout=90)
    assert "ready (" in r.stdout, r.stdout[-400:]
    yield


def test_j16_known_dangerous_command_gets_an_instant_annotation(daemon):
    res = ipc("/analyze-partial", partial="git push --force origin main")
    assert res["status"] == "ok"
    assert res["severity"] in ("HIGH", "CRITICAL"), res
    assert res.get("instant") is True, "rule hits must not wait for the AI"
    assert "history" in res["annotation"].lower(), res["annotation"]


def test_j17_consequence_preview_has_the_documented_fields(daemon):
    res = ipc("/analyze-partial", partial="git push --force origin main")
    cp = res["consequence_preview"]
    for field in ("what_happens", "scope", "reversible", "severity"):
        assert field in cp, f"consequence_preview missing {field}: {cp}"
    assert cp["reversible"] is False, "force-push rewrites remote history; it is not reversible"
    assert "force" in cp["what_happens"].lower()


def test_j19_bracket_syntax_is_stripped_before_analysis(daemon):
    res = ipc("/analyze-partial", partial="chmod -R 777 /var [?what does this do] [@env=prod]")
    text = (res.get("annotation", "") + str(res.get("consequence_preview", ""))).lower()
    assert "what does this do" not in text, f"bracket query leaked into the analysis: {text}"
    assert "[@env" not in text and "[?" not in text
    assert res["severity"] in ("HIGH", "CRITICAL")


def test_b10_unavailable_ai_must_not_report_a_destructive_command_as_low_risk(daemon):
    """With no key the daemon cannot judge `docker system prune -af`. It must say so
    instead of presenting a LOW / reversible verdict for a destructive command."""
    res = ipc("/analyze-partial", partial="docker system prune -af")
    cp = res["consequence_preview"]
    claims_safe = res.get("severity") == "LOW" and cp.get("reversible") is True
    admits_unknown = "unavailable" in res.get("annotation", "").lower()
    assert not (claims_safe and admits_unknown), (
        "daemon says 'AI analysis unavailable' but still reports severity=LOW, "
        f"reversible=True for a destructive command: {res.get('annotation')!r} / {cp}"
    )


def test_b14_an_unavailable_ai_verdict_is_never_served_from_cache(daemon):
    """B14: if the 'AI unavailable' placeholder were cached, a user who later adds an API
    key would keep getting the stale placeholder for that command."""
    first = ipc("/analyze-partial", partial="docker system prune -af")
    second = ipc("/analyze-partial", partial="docker system prune -af")
    assert first.get("cached") is False
    assert second.get("cached") is False, "placeholder verdict was cached and re-served"
