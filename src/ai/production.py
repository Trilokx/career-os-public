from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.config.models import JobSearchConfig
from src.pipeline.models import NormalizedJob
from src.storage.sqlite import JobStore

from .contracts import LayerRun
from .deepseek import DEEPSEEK_PROMPT_VERSION, DEEPSEEK_SCHEMA_VERSION, DeepSeekAssessor
from .decisions import OpenRouterDecisionsProvider
from .jev import JEV_PROMPT_VERSION, JEV_SCHEMA_VERSION, JevClassifier
from .provider import OpenRouterStructuredProvider
from .settings import AISettings


class AIKeyRejected(RuntimeError):
    """OpenRouter refused the key (401/403) or the credit is gone (402). The scan fails loudly instead of degrading."""


@dataclass
class ActiveLayerResult:
    finalists: list[NormalizedJob]
    stats: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    outcomes: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    updated_jobs: dict[str, NormalizedJob] = field(default_factory=dict)


def _record(store: JobStore, run_id: str, layer: str, result: LayerRun,
            prompt_version: str, schema_version: str) -> None:
    for envelope in result.decisions:
        decision = envelope.decision
        store.record_ai_decision(
            run_id=run_id, job_id=str(getattr(decision, "job_id")), layer=layer,
            model_provider=envelope.model_provider, model_name=envelope.model_name,
            model_version=envelope.model_version, prompt_version=prompt_version,
            schema_version=schema_version, input_hash=envelope.input_hash,
            decision=decision.model_dump(mode="json"), confidence=float(getattr(decision, "confidence", 0.0) or 0.0),
            latency_ms=envelope.latency_ms, usage=envelope.usage, provider_cost_usd=envelope.provider_cost_usd,
            shadow_mode=False, error=envelope.error,
        )


def _route(job: NormalizedJob, route: str, outcome: str) -> NormalizedJob:
    filter_result = "candidate" if outcome not in {"jev_reject", "deepseek_reject"} else outcome
    return job.model_copy(update={
        "ai_route": route,
        "pipeline_outcome": outcome,
        "filter_result": filter_result,
        "filter_reason": None if filter_result == "candidate" else outcome,
    })


def _jev(working: list[NormalizedJob], config: JobSearchConfig, store: JobStore, run_id: str, settings: AISettings,
         result: ActiveLayerResult) -> list[NormalizedJob]:
    """Run Jev on `working`, record every decision, and return the jobs it did not reject (shortlist first)."""
    provider = OpenRouterDecisionsProvider(settings.openrouter_api_key, timeout=settings.request_timeout_seconds)

    def cache(job_id: str, input_hash: str):
        return store.cached_ai_decision(layer="jev", job_id=job_id, model_name=settings.jev_model,
                                        prompt_version=JEV_PROMPT_VERSION, input_hash=input_hash)

    jev_run = JevClassifier(provider, settings).classify(working, config, run_id=run_id, cache=cache)
    if jev_run.fatal:
        raise AIKeyRejected(jev_run.fatal)
    _record(store, run_id, "jev", jev_run, JEV_PROMPT_VERSION, JEV_SCHEMA_VERSION)
    routes = {str(getattr(item.decision, "job_id")): item.decision for item in jev_run.decisions}
    survivors: list[NormalizedJob] = []
    for job in working:
        decision = routes.get(job.job_id)
        route = getattr(decision, "overall_triage", "ESCALATE") if decision else "ESCALATE"
        if route == "HARD_REJECT":
            updated = _route(job, "JEV_HARD_REJECT", "jev_reject")
        else:
            updated = _route(job, route, "jev_shortlist" if route == "SHORTLIST" else "jev_escalate")
            survivors.append(updated)
        result.outcomes[job.job_id] = (updated.filter_result, updated.pipeline_outcome, updated.ai_route or "")
        result.updated_jobs[job.job_id] = updated
    result.stats.update({
        "jev_records": len(jev_run.decisions), "jev_requests": jev_run.request_count,
        "jev_cached": sum(bool(item.usage.get("cached")) for item in jev_run.decisions),
        "jev_input_tokens": jev_run.input_tokens, "jev_provider_cost": jev_run.provider_cost_usd,
        "jev_shortlists": sum(getattr(item.decision, "overall_triage", "") == "SHORTLIST" for item in jev_run.decisions),
        "jev_escalations": sum(getattr(item.decision, "overall_triage", "") == "ESCALATE" for item in jev_run.decisions),
        "jev_rejects": sum(getattr(item.decision, "overall_triage", "") == "HARD_REJECT" for item in jev_run.decisions),
        "jev_errors": len(jev_run.errors),
    })
    result.warnings.extend(jev_run.errors)
    # A stable sort keeps the radar ranking within each group; Jev's shortlist goes first into the daily selection.
    return sorted(survivors, key=lambda job: job.ai_route != "SHORTLIST")


def screen_with_jev(jobs: list[NormalizedJob], config: JobSearchConfig, store: JobStore, run_id: str,
                    settings: AISettings) -> ActiveLayerResult:
    """Gatekeeper before the daily selection: every new candidate passes Jev, and only what Jev keeps reaches 'Nieuw'.

    Only a high-confidence HARD_REJECT removes a job; doubt escalates, and a provider failure keeps the job.
    """
    settings.assert_activation_safe()
    result = ActiveLayerResult(finalists=list(jobs))
    result.outcomes = {job.job_id: (job.filter_result, job.pipeline_outcome, job.ai_route or "") for job in jobs}
    result.updated_jobs = {job.job_id: job for job in jobs}
    result.finalists = _jev(list(jobs), config, store, run_id, settings, result)
    return result


def run_production_layers(candidates: list[NormalizedJob], config: JobSearchConfig, store: JobStore,
                          run_id: str, settings: AISettings, include_jev: bool = True) -> ActiveLayerResult:
    """Apply enabled non-shadow layers to the production candidate flow. Set include_jev=False after screen_with_jev."""
    result = ActiveLayerResult(finalists=list(candidates))
    result.outcomes = {job.job_id: (job.filter_result, job.pipeline_outcome, job.ai_route or "") for job in candidates}
    result.updated_jobs = {job.job_id: job for job in candidates}
    settings.assert_activation_safe()
    active_jev = include_jev and settings.jev_enabled and not settings.jev_shadow_mode
    active_deepseek = settings.deepseek_matching_enabled and not settings.deepseek_shadow_mode
    working = list(candidates)
    structured_provider = OpenRouterStructuredProvider(settings.openrouter_api_key, timeout=settings.request_timeout_seconds)

    if active_jev:
        working = _jev(working, config, store, run_id, settings, result)

    if active_deepseek:
        deep_run = DeepSeekAssessor(structured_provider, settings).assess(working, config, run_id=run_id)
        _record(store, run_id, "deepseek", deep_run, DEEPSEEK_PROMPT_VERSION, DEEPSEEK_SCHEMA_VERSION)
        decisions = {str(getattr(item.decision, "job_id")): item.decision for item in deep_run.decisions}
        finalists: list[NormalizedJob] = []
        for job in working:
            decision = decisions.get(job.job_id)
            route = getattr(decision, "recommended_route", "GPT_ESCALATION") if decision else "GPT_ESCALATION"
            if route == "REJECT":
                updated = _route(job, "DEEPSEEK_REJECT", "deepseek_reject")
            elif route == "SHORTLIST":
                updated = _route(job, "DEEPSEEK_SHORTLIST", "deepseek_shortlist")
                finalists.append(updated)
            else:
                updated = _route(job, "GPT_ESCALATION", "gpt_escalation")
                finalists.append(updated)
            result.outcomes[job.job_id] = (updated.filter_result, updated.pipeline_outcome, updated.ai_route or "")
            result.updated_jobs[job.job_id] = updated
        result.stats.update({
            "deepseek_candidates": len(deep_run.decisions), "deepseek_input_tokens": deep_run.input_tokens,
            "deepseek_output_tokens": deep_run.output_tokens, "deepseek_cost": deep_run.provider_cost_usd,
            "deepseek_rejects": sum(getattr(item.decision, "recommended_route", "") == "REJECT" for item in deep_run.decisions),
            "deepseek_shortlists": sum(getattr(item.decision, "recommended_route", "") == "SHORTLIST" for item in deep_run.decisions),
            "deepseek_gpt_escalations": sum(getattr(item.decision, "recommended_route", "") == "GPT_ESCALATION" for item in deep_run.decisions),
            "deepseek_errors": len(deep_run.errors),
        })
        result.warnings.extend(deep_run.errors)
        working = finalists

    if not active_jev and not active_deepseek:
        working = list(candidates)
    result.finalists = working
    result.stats["gpt_finalist_count"] = len(working)
    return result
