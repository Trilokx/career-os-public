from __future__ import annotations

import os
from dataclasses import dataclass


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _openrouter_key() -> str | None:
    """The one shared key (~/.config/careeros/openrouter.env wins over a possibly stale environment)."""
    try:
        from careeros.keys import openrouter_key
    except ImportError:  # radar installed without Career OS
        return os.getenv("OPENROUTER_API_KEY") or None
    return openrouter_key()


@dataclass(frozen=True)
class AISettings:
    openrouter_api_key: str | None
    jev_enabled: bool
    jev_shadow_mode: bool
    jev_model: str
    jev_batch_size: int
    jev_hard_reject_min_probability: float
    jev_shortlist_min_probability: float
    deepseek_matching_enabled: bool
    deepseek_shadow_mode: bool
    deepseek_model: str
    deepseek_reasoning_effort: str | None
    deepseek_concurrency: int
    deepseek_reject_min_confidence: float
    request_timeout_seconds: float
    # 'Worth reviewing' probability at or below which Jev rejects outright; calibrated against GPT verdicts.
    jev_reject_below: float = 0.25
    # Probability at or above which one blocker question (language, experience, seniority, qualification) rejects.
    jev_block_at: float = 0.80
    jev_block_seniority_at: float = 0.95

    @classmethod
    def from_env(cls) -> "AISettings":
        return cls(
            openrouter_api_key=_openrouter_key(),
            jev_enabled=_bool("JEV_ENABLED", False),
            jev_shadow_mode=_bool("JEV_SHADOW_MODE", True),
            jev_model=os.getenv("JEV_MODEL", "typesafe/jev-1.13"),
            jev_batch_size=max(1, _int("JEV_BATCH_SIZE", 20)),
            jev_hard_reject_min_probability=_float("JEV_HARD_REJECT_MIN_PROBABILITY", 0.97),
            jev_shortlist_min_probability=_float("JEV_SHORTLIST_MIN_PROBABILITY", 0.75),
            deepseek_matching_enabled=_bool("DEEPSEEK_MATCHING_ENABLED", False),
            deepseek_shadow_mode=_bool("DEEPSEEK_SHADOW_MODE", True),
            deepseek_model=os.getenv("JOB_MATCH_MODEL", "deepseek/deepseek-v4.1-flash-20260910"),
            deepseek_reasoning_effort=os.getenv("JOB_MATCH_REASONING_EFFORT", "low").strip() or None,
            deepseek_concurrency=max(1, _int("DEEPSEEK_CONCURRENCY", 3)),
            deepseek_reject_min_confidence=_float("DEEPSEEK_REJECT_MIN_CONFIDENCE", 0.90),
            request_timeout_seconds=_float("AI_REQUEST_TIMEOUT_SECONDS", 60.0),
            jev_reject_below=_float("JEV_REJECT_BELOW", 0.25),
            jev_block_at=_float("JEV_BLOCK_AT", 0.80),
            jev_block_seniority_at=_float("JEV_BLOCK_SENIORITY_AT", 0.95),
        )

    def assert_activation_safe(self) -> None:
        if (self.jev_enabled or self.deepseek_matching_enabled) and not self.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY is required when an AI layer is enabled")
