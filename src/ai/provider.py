from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from .models import schema_for


class AIProviderError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable

    @property
    def auth_failure(self) -> bool:
        """A wrong, revoked or exhausted key: every further call fails the same way, so the run must stop loudly."""
        return self.status_code in {401, 402, 403}


@dataclass(frozen=True)
class StructuredCompletion:
    decision: BaseModel
    model_name: str
    model_version: str | None
    provider: str | None
    usage: dict[str, Any]
    provider_cost_usd: float | None
    latency_ms: int
    response_id: str | None


class OpenRouterStructuredProvider:
    """Small OpenRouter JSON-schema boundary with bounded retries."""

    def __init__(self, api_key: str | None = None, timeout: float = 60.0,
                 base_url: str | None = None) -> None:
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        self.timeout = timeout
        self.base_url = (base_url or os.getenv("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1").rstrip("/")

    def complete_json(self, *, model: str, system_prompt: str, user_prompt: str,
                      output_model: type[BaseModel], schema_name: str, max_tokens: int = 4000,
                      temperature: float = 0.0, require_parameters: bool = True,
                      reasoning_effort: str | None = None) -> StructuredCompletion:
        if not self.api_key:
            raise AIProviderError("OPENROUTER_API_KEY is not set", retryable=False)
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_schema", "json_schema": schema_for(output_model, schema_name)},
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        if require_parameters:
            payload["provider"] = {"require_parameters": True}
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "job-radar/2.0",
        }
        last_error: Exception | None = None
        for attempt in range(3):
            started = time.monotonic()
            try:
                with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=15.0)) as client:
                    response = client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                if response.status_code in {408, 429, 500, 502, 503, 504, 529}:
                    last_error = AIProviderError(
                        f"OpenRouter returned retryable HTTP {response.status_code}",
                        status_code=response.status_code, retryable=True,
                    )
                else:
                    response.raise_for_status()
                    latency_ms = int((time.monotonic() - started) * 1000)
                    return self._parse_response(response, output_model, model, latency_ms)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                raise AIProviderError(f"OpenRouter HTTP {status}", status_code=status, retryable=False) from exc
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = AIProviderError(f"OpenRouter transport failure: {type(exc).__name__}", retryable=True)
            if attempt < 2:
                delay = 0.5 * (2**attempt)
                if isinstance(last_error, AIProviderError) and last_error.status_code in {429, 529}:
                    retry_after = response.headers.get("Retry-After", "") if "response" in locals() else ""
                    if retry_after.isdigit():
                        delay = max(delay, int(retry_after))
                time.sleep(delay)
        raise AIProviderError(str(last_error or "OpenRouter request failed after 3 attempts"), retryable=True)

    @staticmethod
    def _parse_response(response: httpx.Response, output_model: type[BaseModel], requested_model: str,
                        latency_ms: int) -> StructuredCompletion:
        body = response.json()
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("OpenRouter response did not contain message content", status_code=200, retryable=False) from exc
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        if not isinstance(content, str):
            raise AIProviderError("OpenRouter message content was not text", status_code=200, retryable=False)
        fenced = re.search(r"```(?:json)?\s*(.*?)```", content, re.IGNORECASE | re.DOTALL)
        if fenced:
            content = fenced.group(1)
        try:
            parsed = json.loads(content)
            decision = output_model.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise AIProviderError(
                f"OpenRouter returned invalid structured output: {type(exc).__name__}",
                status_code=200, retryable=False,
            ) from exc
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
        cost = _number(usage.get("cost", usage.get("total_cost", usage.get("cost_usd"))))
        return StructuredCompletion(
            decision=decision,
            model_name=requested_model,
            model_version=str(body.get("model") or requested_model),
            provider=str(body.get("provider") or "") or None,
            usage=usage,
            provider_cost_usd=cost,
            latency_ms=latency_ms,
            response_id=str(body.get("id") or "") or None,
        )


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
