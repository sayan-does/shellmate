"""B35: after a key is rotated or revoked, `sm status` must say so. It used to say "AI advice on (Groq)"
while every answer silently degraded, because a 401 from the model list was treated as 'cannot tell'."""
import asyncio

import shellmate.providers.router as router


class _Provider:
    model = "some-model"

    def is_available(self):
        return True

    async def list_available_models(self):
        return ["some-model"]


def _check(monkeypatch, *, key="gsk_x", verdict=(False, "Key is invalid or unauthorized (401)")):
    monkeypatch.setattr(router, "_risk_provider_order", lambda: ["groq"])
    monkeypatch.setattr(router, "_provider_instance", lambda name: _Provider())
    monkeypatch.setattr(router, "_apply_role_model", lambda provider, role: None)
    monkeypatch.setattr("shellmate.config.credentials.get_api_key", lambda name: key)
    calls = []

    def fake_validate(cred, k, **kw):
        calls.append((cred, k))
        return verdict

    monkeypatch.setattr("shellmate.providers.validate_keys.validate_api_key", fake_validate)
    return asyncio.run(router.check_risk_model_reachable()), calls


def test_a_rejected_key_produces_a_plain_actionable_warning(monkeypatch):
    w, calls = _check(monkeypatch)
    assert calls, "the key was never checked"
    assert w and "rejected" in w["message"] and "sm config key" in w["message"], w
    assert "GROQ_API_KEY" in w["message"] and w["message"].isascii() and len(w["message"]) <= 200


def test_an_unreachable_provider_does_not_cry_wolf(monkeypatch):
    w, _ = _check(monkeypatch, verdict=(False, "Could not reach provider: timed out"))
    assert w is None


def test_a_rate_limit_is_not_a_rejected_key(monkeypatch):
    w, _ = _check(monkeypatch, verdict=(False, "Rate limited (429); try again later"))
    assert w is None


def test_a_valid_key_is_silent(monkeypatch):
    w, _ = _check(monkeypatch, verdict=(True, "Key is valid"))
    assert w is None


def test_no_key_means_no_check_and_no_warning(monkeypatch):
    w, calls = _check(monkeypatch, key="")
    assert w is None and not calls
