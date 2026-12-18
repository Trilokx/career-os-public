from __future__ import annotations

from collections import Counter
from typing import Any

from src.config.models import JobSearchConfig
from src.pipeline.models import NormalizedJob
from src.storage.sqlite import JobStore

from .contracts import LayerRun
from .decisions import OpenRouterDecisionsProvider
from .deepseek import DEEPSEEK_PROMPT_VERSION, DEEPSEEK_SCHEMA_VERSION, DeepSeekAssessor
from .jev import JEV_PROMPT_VERSION, JEV_SCHEMA_VERSION, JevClassifier
from .provider import OpenRouterStructuredProvider
from .settings import AISettings


def empty_ai_stats() -> dict[str, Any]:
    return {
        "jev_records": 0, "jev_requests": 0, "jev_input_tokens": None, "jev_provider_cost": None,
        "jev_shortlists": 0, "jev_escalations": 0, "jev_rejects": 0, "jev_errors": 0,
        "deepseek_candidates": 0, "deepseek_input_tokens": None, "deepseek_output_tokens": None,
        "deepseek_cost": None, "deepseek_rejects": 0, "deepseek_shortlists": 0,
        "deepseek_gpt_escalations": 0, "deepseek_errors": 0, "gpt_finalist_count": 0,
    }


def _record_run(store: JobStore, run_id: str, layer: str, result: LayerRun,
                prompt_version: str, schema_version: str) -> None:
    for envelope in result.decisions:
        decision = envelope.decision
        store.record_ai_decision(
            run_id=run_id,
            job_id=str(getattr(decision, "job_id")),
            layer=layer,
            model_provider=envelope.model_provider,
            model_name=envelope.model_name,
            model_version=envelope.model_version,
            prompt_version=prompt_version,
            schema_version=schema_version,
            input_hash=envelope.input_hash,
            decision=decision.model_dump(mode="json"),
            confidence=float(getattr(decision, "confidence", 0.0) or 0.0),
            latency_ms=envelope.latency_ms,
            usage=envelope.usage,
            provider_cost_usd=envelope.provider_cost_usd,
            shadow_mode=True,
            error=envelope.error,
        )


def _layer_stats(prefix: str, result: LayerRun, route_field: str) -> dict[str, Any]:
    routes = Counter(str(getattr(item.decision, route_field, "unknown")) for item in result.decisions)
    if prefix == "jev":
        return {
            "jev_records": len(result.decisions), "jev_requests": result.request_count,
            "jev_input_tokens": result.input_tokens, "jev_provider_cost": result.provider_cost_usd,
            "jev_shortlists": routes.get("SHORTLIST", 0), "jev_escalations": routes.get("ESCALATE", 0),
            "jev_rejects": routes.get("HARD_REJECT", 0), "jev_errors": len(result.errors),
        }
    return {
        "deepseek_candidates": len(result.decisions), "deepseek_input_tokens": result.input_tokens,
        "deepseek_output_tokens": result.output_tokens, "deepseek_cost": result.provider_cost_usd,
        "deepseek_rejects": routes.get("REJECT", 0), "deepseek_shortlists": routes.get("SHORTLIST", 0),
        "deepseek_gpt_escalations": routes.get("GPT_ESCALATION", 0), "deepseek_errors": len(result.errors),
    }


def run_shadow_layers(candidates: list[NormalizedJob], config: JobSearchConfig, store: JobStore,
                      run_id: str, settings: AISettings) -> tuple[dict[str, Any], list[str]]:
    """Run enabled AI layers without changing candidate selection or routing."""
    settings.assert_activation_safe()
    stats = empty_ai_stats()
    warnings: list[str] = []
    if not settings.jev_enabled and not settings.deepseek_matching_enabled:
        return stats, warnings

    structured_provider = OpenRouterStructuredProvider(settings.openrouter_api_key, timeout=settings.request_timeout_seconds)
    decisions_provider = OpenRouterDecisionsProvider(settings.openrouter_api_key, timeout=settings.request_timeout_seconds)
    jev_jobs = candidates
    if settings.jev_enabled:
        result = JevClassifier(decisions_provider, settings).classify(jev_jobs, config, run_id=run_id)
        _record_run(store, run_id, "jev", result, JEV_PROMPT_VERSION, JEV_SCHEMA_VERSION)
        stats.update(_layer_stats("jev", result, "overall_triage"))
        warnings.extend(result.errors)
        route_by_job = {str(getattr(item.decision, "job_id")): getattr(item.decision, "overall_triage") for item in result.decisions}
        jev_jobs = [job for job in candidates if route_by_job.get(job.job_id) in {"SHORTLIST", "ESCALATE"}]

    if settings.deepseek_matching_enabled:
        result = DeepSeekAssessor(structured_provider, settings).assess(jev_jobs, config, run_id=run_id)
        _record_run(store, run_id, "deepseek", result, DEEPSEEK_PROMPT_VERSION, DEEPSEEK_SCHEMA_VERSION)
        stats.update(_layer_stats("deepseek", result, "recommended_route"))
        warnings.extend(result.errors)
        stats["gpt_finalist_count"] = sum(
            str(getattr(item.decision, "recommended_route", "")) in {"SHORTLIST", "GPT_ESCALATION"}
            for item in result.decisions
        )
    return stats, warnings
