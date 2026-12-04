"""Contract tests for the Gemini provider (recorded response shapes, no network)."""

import json

import httpx
import pytest

from app.services.agent import registry
from app.services.agent.base import GeneratedEmail, ProviderError
from app.services.agent.gemini import GeminiProvider

KEY = "AIzaSy-test-key-0000"


def interaction(steps, status="completed"):
    return {
        "id": "v1_abc",
        "status": status,
        "object": "interaction",
        "model": "gemini-4-hydrogen",
        "steps": steps,
    }


def email_call(subject="Oportunidade FCL", body="<p>Olá Ana</p>", name="write_email"):
    return {
        "type": "function_call",
        "id": "call1",
        "name": name,
        "arguments": {"subject": subject, "body_html": body},
    }


def google_error(code, status, message, reason=None):
    details = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}] if reason else []
    return {"error": {"code": code, "message": message, "status": status, "details": details}}


def provider_with(handler, model="gemini-4-hydrogen"):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiProvider(KEY, model, base_url="https://gemini.test", client=client)


def test_request_shape_and_parsing():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        steps = [{"type": "thought", "signature": "x"}, email_call()]
        return httpx.Response(200, json=interaction(steps))

    out = provider_with(handler).generate(
        system="SYS", payload={"recipient": {"name": "Ana"}}, max_tokens=700
    )
    assert out == GeneratedEmail(subject="Oportunidade FCL", body_html="<p>Olá Ana</p>")
    body = seen["body"]
    assert seen["url"] == "https://gemini.test/v1beta/interactions"
    assert seen["headers"]["x-goog-api-key"] == KEY and seen["headers"]["Api-Revision"]
    assert body["model"] == "gemini-4-hydrogen" and body["store"] is False
    assert body["system_instruction"] == "SYS"
    assert "<data>" in body["input"] and "Ana" in body["input"]
    assert body["tools"][0]["type"] == "function" and body["tools"][0]["name"] == "write_email"
    assert body["tools"][0]["parameters"]["required"] == ["subject", "body_html"]
    config = body["generation_config"]
    assert config["tool_choice"] == {"allowed_tools": {"mode": "any", "tools": ["write_email"]}}
    assert config["max_output_tokens"] > 700  # room for thinking
    assert KEY not in json.dumps(body)  # the key travels only in the header


@pytest.mark.parametrize(
    "status,payload,retryable,text",
    [
        (
            400,
            google_error(
                400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", "API_KEY_INVALID"
            ),
            False,
            "rejected the gemini api key",
        ),
        (
            403,
            google_error(403, "PERMISSION_DENIED", "Gemini API has not been used in project"),
            False,
            "no permission",
        ),
        (404, google_error(404, "NOT_FOUND", "models/gemini-x is not found"), False, "not found"),
        (429, google_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded"), True, "quota"),
        (500, google_error(500, "INTERNAL", "oops"), True, "error 500"),
        (503, google_error(503, "UNAVAILABLE", "overloaded"), True, "error 503"),
        (
            400,
            google_error(400, "INVALID_ARGUMENT", "Invalid value at tools[0]"),
            False,
            "rejected the request",
        ),
    ],
)
def test_errors_are_translated_and_never_leak_the_key(status, payload, retryable, text):
    with pytest.raises(ProviderError) as info:
        provider_with(lambda r: httpx.Response(status, json=payload)).generate(
            system="s", payload={}, max_tokens=10
        )
    assert info.value.retryable is retryable
    assert text in info.value.message.lower()
    assert KEY not in info.value.message


@pytest.mark.parametrize(
    "steps,status",
    [
        ([email_call(subject="two\nlines")], "completed"),
        ([email_call(body="   ")], "completed"),
        ([email_call(name="other_function")], "completed"),
        (
            [{"type": "model_output", "content": [{"type": "text", "text": "Here is your email"}]}],
            "completed",
        ),
        ([], "incomplete"),
        ([{"type": "function_call", "name": "write_email", "arguments": "not-an-object"}], "completed"),
    ],
)
def test_bad_output_is_a_retryable_error(steps, status):
    with pytest.raises(ProviderError) as info:
        provider_with(lambda r: httpx.Response(200, json=interaction(steps, status))).generate(
            system="s", payload={}, max_tokens=10
        )
    assert info.value.retryable


def test_network_failure_is_retryable():
    def boom(request):
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(ProviderError) as info:
        provider_with(boom).generate(system="s", payload={}, max_tokens=10)
    assert info.value.retryable


def test_verify_reads_the_model_without_generating():
    seen = []

    def handler(request: httpx.Request):
        seen.append((request.method, request.url.path))
        return httpx.Response(200, json={"name": "models/gemini-4-hydrogen"})

    provider_with(handler).verify()
    assert seen == [("GET", "/v1beta/models/gemini-4-hydrogen")]
    bad = google_error(400, "INVALID_ARGUMENT", "API key not valid.", "API_KEY_INVALID")
    with pytest.raises(ProviderError, match="rejected the Gemini API key") as info:
        provider_with(lambda r: httpx.Response(400, json=bad)).verify()
    assert info.value.retryable is False


def test_registry_builds_gemini_with_its_own_model(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-neon")
    get_settings.cache_clear()
    try:
        assert "gemini" in registry.provider_names() and "anthropic" in registry.provider_names()
        provider = registry.build_provider("gemini", KEY)
        assert isinstance(provider, GeminiProvider) and provider.model == "gemini-4-neon"
        assert registry.build_provider("anthropic", "sk-ant-x").model == get_settings().agent_model  # type: ignore[attr-defined]
    finally:
        monkeypatch.delenv("GEMINI_MODEL")
        get_settings.cache_clear()


def test_gemini_key_can_be_saved_through_the_api(make, client, db, monkeypatch):
    """Saving goes through the real Gemini provider (HTTP mocked): verified, encrypted, masked."""
    from sqlalchemy import select

    from app.models.system import AgentCredential
    from app.services import crypto

    calls = []

    def handler(request: httpx.Request):
        calls.append(request.url.path)
        return httpx.Response(200, json={"name": "models/gemini-4-hydrogen"})

    real_init = GeminiProvider.__init__

    def init(self, token, model, base_url="https://gemini.test", client=None):
        real_init(
            self,
            token,
            model,
            base_url="https://gemini.test",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )

    monkeypatch.setattr(GeminiProvider, "__init__", init)
    admin = make.admin_headers()
    r = client.put(
        "/api/v1/settings/agent-credentials", headers=admin, json={"provider": "gemini", "token": KEY}
    )
    assert r.status_code == 200, r.text
    assert r.json()["provider"] == "gemini" and r.json()["masked"] == "…0000" and KEY not in r.text
    assert calls == ["/v1beta/models/gemini-4-hydrogen"]
    row = db.scalar(select(AgentCredential))
    assert crypto.decrypt(row.token_encrypted) == KEY
    assert "gemini" in client.get("/api/v1/settings/agent-credentials", headers=admin).json()["providers"]
