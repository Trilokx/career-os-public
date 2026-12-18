from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from src.config.models import JobSearchConfig
from src.pipeline.models import NormalizedJob

from .contracts import DecisionEnvelope, LayerRun
from .jev import _candidate_profile, _criteria, _job_payload
from .models import DeepSeekAssessment
from .provider import AIProviderError, OpenRouterStructuredProvider
from .settings import AISettings

DEEPSEEK_PROMPT_VERSION = "deepseek-match-v2.0.0"
DEEPSEEK_SCHEMA_VERSION = "1"


def _json_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _fallback(job: NormalizedJob, reason: str) -> DeepSeekAssessment:
    return DeepSeekAssessment(
        job_id=job.job_id,
        career_track="unknown",
        career_level="unknown",
        professional_fit="unknown",
        project_evidence_fit="unknown",
        realistic_stretch="unknown",
        critical_gaps=[],
        preferred_gaps=[],
        location_fit="unclear",
        salary_fit="unknown",
        career_growth="unknown",
        technical_growth="unknown",
        region_strategic_value="none",
        recommended_route="GPT_ESCALATION",
        confidence=0.0,
        escalate_to_gpt56=True,
        rationale=reason,
    )


def apply_deepseek_safety(assessment: DeepSeekAssessment, settings: AISettings) -> DeepSeekAssessment:
    if assessment.recommended_route == "REJECT" and assessment.confidence < settings.deepseek_reject_min_confidence:
        return assessment.model_copy(update={
            "recommended_route": "GPT_ESCALATION",
            "escalate_to_gpt56": True,
            "rationale": assessment.rationale + " | safety: reject confidence below threshold",
        })
    if assessment.escalate_to_gpt56 and assessment.recommended_route != "GPT_ESCALATION":
        return assessment.model_copy(update={"recommended_route": "GPT_ESCALATION"})
    return assessment


class DeepSeekAssessor:
    def __init__(self, provider: OpenRouterStructuredProvider, settings: AISettings) -> None:
        self.provider = provider
        self.settings = settings

    def assess(self, jobs: list[NormalizedJob], config: JobSearchConfig, run_id: str | None = None) -> LayerRun:
        result = LayerRun()
        profile = _candidate_profile(config)
        criteria = _criteria(config)

        def assess_one(job: NormalizedJob) -> DecisionEnvelope:
            payload = {"candidate_profile": profile, "criteria": criteria, "job": _job_payload(job)}
            try:
                completion = self.provider.complete_json(
                    model=self.settings.deepseek_model,
                    system_prompt=self._system_prompt(),
                    user_prompt=json.dumps(payload, ensure_ascii=False, default=str),
                    output_model=DeepSeekAssessment,
                    schema_name="deepseek_assessment",
                    max_tokens=5000,
                    reasoning_effort=self.settings.deepseek_reasoning_effort,
                )
                assessment = apply_deepseek_safety(completion.decision, self.settings)
                return DecisionEnvelope(
                    decision=assessment,
                    input_hash=_json_hash({"job": _job_payload(job), "profile": profile, "criteria": criteria,
                                           "prompt": DEEPSEEK_PROMPT_VERSION, "schema": DEEPSEEK_SCHEMA_VERSION}),
                    model_name=self.settings.deepseek_model,
                    model_provider="openrouter",
                    model_version=completion.model_version,
                    usage=completion.usage,
                    provider_cost_usd=completion.provider_cost_usd,
                    latency_ms=completion.latency_ms,
                )
            except (AIProviderError, ValueError, TypeError) as exc:
                message = f"deepseek: {type(exc).__name__}: {exc}"
                return DecisionEnvelope(
                    decision=_fallback(job, "provider failure; escalated safely to GPT/OpenAI review"),
                    input_hash=_json_hash({"job": _job_payload(job), "profile": profile, "criteria": criteria,
                                           "prompt": DEEPSEEK_PROMPT_VERSION, "schema": DEEPSEEK_SCHEMA_VERSION}),
                    model_name=self.settings.deepseek_model,
                    model_provider="openrouter",
                    error=message,
                )

        with ThreadPoolExecutor(max_workers=self.settings.deepseek_concurrency) as pool:
            envelopes = list(pool.map(assess_one, jobs))
        result.decisions = envelopes
        result.request_count = len(envelopes)
        result.errors = [item.error for item in envelopes if item.error]
        return result

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are a cheap junior recruiter doing medium-complexity matching. You do not write final motivation "
            "letters and you do not claim official eligibility. Use the supplied normalized vacancy, live criteria, "
            "professional experience and project evidence. Personal project evidence is capability evidence, never "
            "paid employment. Distinguish hard requirements from preferences. Unknown published salary is not a "
            "rejection. Unknown or ambiguous legal/location matters must escalate. Return exactly the requested JSON "
            "schema. Routes are REJECT, SHORTLIST, or GPT_ESCALATION. Use REJECT only with high confidence."
        )
