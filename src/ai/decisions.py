from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from .provider import AIProviderError


@dataclass(frozen=True)
class DecisionsCompletion:
    answers: dict[str, dict[str, Any]]
    model_name: str
    model_version: str | None
    provider: str | None
    usage: dict[str, Any]
    provider_cost_usd: float | None
    latency_ms: int
    response_id: str | None


class OpenRouterDecisionsProvider:
    """OpenRouter alpha Decisions boundary for decision models such as Jev."""

    def __init__(self, api_key: str | None = None, timeout: float = 60.0,
                 base_url: str | None = None) -> None:
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        self.timeout = timeout
        self.base_url = (base_url or os.getenv("OPENROUTER_DECISIONS_BASE_URL") or "https://openrouter.ai").rstrip("/")

    def decide(self, *, model: str, state: Any, questions: dict[str, dict[str, Any]],
               session_id: str | None = None, trace: dict[str, Any] | None = None) -> DecisionsCompletion:
        if not self.api_key:
            raise AIProviderError("OPENROUTER_API_KEY is not set", retryable=False)
        payload: dict[str, Any] = {"model": model, "state": state, "questions": questions}
        if session_id:
            payload["session_id"] = session_id[:256]
        if trace:
            payload["trace"] = trace
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "job-radar/2.0",
        }
        last_error: Exception | None = None
        for attempt in range(3):
            started = time.monotonic()
            response: httpx.Response | None = None
            try:
                with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=15.0)) as client:
                    response = client.post(f"{self.base_url}/api/alpha/decisions", headers=headers, json=payload)
                if response.status_code in {408, 429, 500, 502, 503, 504, 524, 529}:
                    last_error = AIProviderError(
                        f"OpenRouter Decisions returned retryable HTTP {response.status_code}",
                        status_code=response.status_code,
                        retryable=True,
                    )
                else:
                    response.raise_for_status()
                    latency_ms = int((time.monotonic() - started) * 1000)
                    return self._parse_response(response, model, latency_ms)
            except httpx.HTTPStatusError as exc:
                raise AIProviderError(
                    f"OpenRouter Decisions HTTP {exc.response.status_code}",
                    status_code=exc.response.status_code,
                    retryable=False,
                ) from exc
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = AIProviderError(f"OpenRouter Decisions transport failure: {type(exc).__name__}", retryable=True)
            if attempt < 2:
                delay = 0.5 * (2**attempt)
                retry_after = response.headers.get("Retry-After", "") if response is not None else ""
                if retry_after.isdigit():
                    delay = max(delay, int(retry_after))
                time.sleep(delay)
        raise AIProviderError(str(last_error or "OpenRouter Decisions request failed after 3 attempts"), retryable=True)

    @staticmethod
    def _parse_response(response: httpx.Response, requested_model: str, latency_ms: int) -> DecisionsCompletion:
        body = response.json()
        answers = body.get("answers")
        if not isinstance(answers, dict):
            raise AIProviderError("OpenRouter Decisions response did not contain answers", status_code=200, retryable=False)
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
        return DecisionsCompletion(
            answers=answers,
            model_name=requested_model,
            model_version=str(body.get("model") or requested_model),
            provider=str(body.get("provider") or "") or None,
            usage=usage,
            provider_cost_usd=_number(usage.get("cost")),
            latency_ms=latency_ms,
            response_id=str(body.get("id") or "") or None,
        )


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
