"""The 'your AI model is not accessible' warning must tell the user something they can DO."""

import asyncio

import pytest

import shellmate.providers.router as router


class _FakeProvider:
    model = "qwen/missing-model"

    def is_available(self):
        return True

    async def list_available_models(self):
        return ["llama-a", "llama-b", "mixtral-c"]


def _warning(monkeypatch):
    monkeypatch.setattr(router, "_risk_provider_order", lambda: ["groq"])
    monkeypatch.setattr(router, "_provider_instance", lambda name: _FakeProvider())
    monkeypatch.setattr(router, "_apply_role_model", lambda provider, role: None)

    async def _no_key_check(name):          # hermetic: never call a provider with a developer's real key
        return None

    monkeypatch.setattr(router, "_rejected_key_warning", _no_key_check)
    return asyncio.run(router.check_risk_model_reachable())


def test_warning_names_a_real_command_and_the_usable_models(monkeypatch):
    w = _warning(monkeypatch)
    assert w, "expected a warning for a model the key cannot use"
    msg = w["message"]
    assert "sm config set providers.risk_analysis.model" in msg, msg
    for model in ("llama-a", "llama-b", "mixtral-c"):
        assert model in msg, f"{model} missing: {msg}"
    assert "qwen/missing-model" in msg


def test_warning_does_not_point_at_a_list_status_no_longer_prints(monkeypatch):
    msg = _warning(monkeypatch)["message"]
    assert "sm status" not in msg and "config.yaml" not in msg, msg
    assert msg.isascii() and len(msg) <= 360, (len(msg), msg)
