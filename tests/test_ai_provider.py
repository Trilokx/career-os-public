import json

import httpx
import pytest
from pydantic import BaseModel, ConfigDict

from src.ai.decisions import OpenRouterDecisionsProvider
from src.ai.provider import AIProviderError, OpenRouterStructuredProvider


class Echo(BaseModel):
    value: int
    model_config = ConfigDict(extra="forbid")


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def post(self, url, headers, json):
        self.calls.append((url, headers, json))
        return self.response


def test_openrouter_structured_request_and_usage(monkeypatch):
    response = httpx.Response(200, request=httpx.Request("POST", "https://openrouter.test/chat/completions"), json={
        "id": "resp-1", "model": "model-version", "provider": "test-provider",
        "choices": [{"message": {"content": '{"value": 7}'}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 4, "cost": 0.0012},
    })
    client = FakeClient(response)
    monkeypatch.setattr(httpx, "Client", lambda **_: client)
    provider = OpenRouterStructuredProvider("secret", base_url="https://openrouter.test")
    result = provider.complete_json(model="model", system_prompt="system", user_prompt="user", output_model=Echo, schema_name="echo", reasoning_effort="low")
    assert result.decision.value == 7
    assert result.provider_cost_usd == 0.0012
    assert result.model_version == "model-version"
    payload = client.calls[0][2]
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert payload["provider"]["require_parameters"] is True
    assert payload["reasoning_effort"] == "low"


def test_openrouter_invalid_structured_output_is_visible(monkeypatch):
    response = httpx.Response(200, request=httpx.Request("POST", "https://openrouter.test/chat/completions"), json={
        "choices": [{"message": {"content": '{"value": "not-an-int"}'}}],
    })
    monkeypatch.setattr(httpx, "Client", lambda **_: FakeClient(response))
    provider = OpenRouterStructuredProvider("secret", base_url="https://openrouter.test")
    with pytest.raises(AIProviderError, match="invalid structured output"):
        provider.complete_json(model="model", system_prompt="system", user_prompt="user", output_model=Echo, schema_name="echo", reasoning_effort="low")


def test_openrouter_decisions_request_shape(monkeypatch):
    response = httpx.Response(200, request=httpx.Request("POST", "https://openrouter.test/api/alpha/decisions"), json={
        "id": "gen-dec-1", "model": "typesafe/jev-1.13-20260917", "provider": "TypeSafe",
        "answers": {"overall_triage": {"type": "choice", "choice": "SHORTLIST", "confidence": 0.9}},
        "usage": {"input_tokens": 10, "output_tokens": 4, "cost": 0.0012},
    })
    client = FakeClient(response)
    monkeypatch.setattr(httpx, "Client", lambda **_: client)
    provider = OpenRouterDecisionsProvider("secret", base_url="https://openrouter.test")
    result = provider.decide(
        model="typesafe/jev-1.13", state={"job": "test"},
        questions={"overall_triage": {"type": "choice", "instructions": "Choose", "criteria": {"SHORTLIST": "yes"}}},
        session_id="session",
    )
    assert result.answers["overall_triage"]["choice"] == "SHORTLIST"
    assert result.model_version == "typesafe/jev-1.13-20260917"
    payload = client.calls[0][2]
    assert payload["state"] == {"job": "test"}
    assert payload["questions"]["overall_triage"]["type"] == "choice"
    assert payload["session_id"] == "session"
