from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel


@dataclass
class DecisionEnvelope:
    decision: BaseModel
    input_hash: str
    model_name: str
    model_provider: str
    model_version: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    provider_cost_usd: float | None = None
    latency_ms: int | None = None
    error: str | None = None


@dataclass
class LayerRun:
    decisions: list[DecisionEnvelope] = field(default_factory=list)
    request_count: int = 0
    errors: list[str] = field(default_factory=list)
    # Set when the provider rejected the key or credit; the remaining calls were skipped.
    fatal: str | None = None

    @property
    def input_tokens(self) -> int | None:
        values = [_int_or_none(item.usage.get("prompt_tokens", item.usage.get("input_tokens"))) for item in self.decisions]
        present = [value for value in values if value is not None]
        return sum(present) if present else None

    @property
    def output_tokens(self) -> int | None:
        values = [_int_or_none(item.usage.get("completion_tokens", item.usage.get("output_tokens"))) for item in self.decisions]
        present = [value for value in values if value is not None]
        return sum(present) if present else None

    @property
    def provider_cost_usd(self) -> float | None:
        values = [item.provider_cost_usd for item in self.decisions if item.provider_cost_usd is not None]
        return sum(values) if values else None

    @property
    def average_latency_ms(self) -> float | None:
        values = [item.latency_ms for item in self.decisions if item.latency_ms is not None]
        return sum(values) / len(values) if values else None


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
