from pathlib import Path

from src.ai.decisions import DecisionsCompletion
from src.ai.deepseek import DeepSeekAssessor
from src.ai.jev import JevClassifier, apply_jev_safety, route_from_evidence
from src.ai.contracts import DecisionEnvelope, LayerRun
from src.ai.models import DeepSeekAssessment, JevDecision
from src.ai.provider import AIProviderError, StructuredCompletion
from src.ai.settings import AISettings
from src.pipeline.normalize import normalize_row
from src.storage.sqlite import JobStore

SCORE_INDEX = {"none": 0, "weak": 1, "moderate": 2, "strong": 3, "unknown": 4}


def settings(**overrides):
    values = dict(
        openrouter_api_key="test-key", jev_enabled=True, jev_shadow_mode=True, jev_model="typesafe/jev-1.13",
        jev_batch_size=20, jev_hard_reject_min_probability=0.97, jev_shortlist_min_probability=0.75,
        deepseek_matching_enabled=False, deepseek_shadow_mode=True,
        deepseek_model="deepseek/deepseek-v4.1-flash-20260910", deepseek_reasoning_effort="low", deepseek_concurrency=3, deepseek_reject_min_confidence=0.90,
        request_timeout_seconds=10.0,
    )
    values.update(overrides)
    return AISettings(**values)


def make_job(title="Implementation Specialist", job_id="job-1"):
    return normalize_row({
        "url": f"https://example.test/{job_id}", "title": title, "company": "Example",
        "ats_type": "ashby", "ats_id": job_id, "location": "Remote worldwide",
        "description": "customer onboarding and SaaS implementation",
    })


def make_jev(job_id="job-1", triage="SHORTLIST", confidence=0.9, **overrides):
    values = dict(
        job_id=job_id, career_track="tech_implementation", career_level="target_hbo",
        role_family="implementation", seniority="medior", remote_scope="remote_global",
        work_location_fit="remote_global_confirmed", office_requirement="fully_remote",
        employer_geo="international_other", region_strategic_value="none", salary_signal="unknown",
        employment_type="full_time", professional_experience_match="moderate", project_evidence_relevance="strong",
        implementation_relevance="strong", onboarding_relevance="strong", process_relevance="moderate",
        digital_transformation_relevance="moderate", public_sector_relevance="none", automation_relevance="strong",
        customer_facing_relevance="moderate", technical_depth="moderate", nl_eu_eligibility="strong",
        software_engineering_depth="none", sales_call_center_signal="none", mandatory_qualification_gap="none",
        professional_requirement_gap="weak", obvious_location_reject=False, obvious_seniority_reject=False,
        obvious_salary_reject=False, obvious_career_level_reject=False, obvious_hard_requirement_gap=False,
        overall_triage=triage, confidence=confidence, rationale="test", risk_flags=[],
    )
    values.update(overrides)
    return JevDecision(**values)


def answers_from(decision: JevDecision):
    answers = {}
    for field in (
        "career_track", "career_level", "role_family", "seniority", "remote_scope", "work_location_fit",
        "office_requirement", "employer_geo", "region_strategic_value", "salary_signal", "employment_type",
    ):
        answers[field] = {"type": "choice", "choice": getattr(decision, field), "confidence": 0.9}
    for field in (
        "professional_experience_match", "project_evidence_relevance", "implementation_relevance",
        "onboarding_relevance", "process_relevance", "digital_transformation_relevance",
        "public_sector_relevance", "automation_relevance", "customer_facing_relevance", "technical_depth",
        "nl_eu_eligibility", "software_engineering_depth", "sales_call_center_signal",
        "mandatory_qualification_gap", "professional_requirement_gap",
    ):
        answers[field] = {"type": "score", "score": SCORE_INDEX[getattr(decision, field)], "confidence": decision.confidence}
    for field in (
        "obvious_location_reject", "obvious_seniority_reject", "obvious_salary_reject",
        "obvious_career_level_reject", "obvious_hard_requirement_gap",
    ):
        answers[field] = {"type": "noul", "noul": 1.0 if getattr(decision, field) else 0.0}
    answers["overall_triage"] = {
        "type": "choice", "choice": decision.overall_triage, "confidence": decision.confidence,
        "probabilities": {decision.overall_triage: decision.confidence},
    }
    return answers


class FakeDecisionsProvider:
    def __init__(self, completion, fail_job_ids=()):
        self.completion = completion
        self.fail_job_ids = set(fail_job_ids)

    def decide(self, **kwargs):
        job_id = (kwargs.get("trace") or {}).get("generation_name")
        if job_id in self.fail_job_ids:
            raise AIProviderError("simulated provider failure", retryable=True)
        return self.completion


class FakeStructuredProvider:
    def __init__(self, result):
        self.result = result

    def complete_json(self, **kwargs):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def decisions_completion(decision: JevDecision, cost=0.001):
    return DecisionsCompletion(
        answers=answers_from(decision), model_name="typesafe/jev-1.13",
        model_version="typesafe/jev-1.13-20260917", provider="TypeSafe",
        usage={"input_tokens": 100, "output_tokens": 50, "cost": cost},
        provider_cost_usd=cost, latency_ms=123, response_id="resp-1",
    )


def structured_completion(decision, cost=0.001):
    return StructuredCompletion(
        decision=decision, model_name="model", model_version="model-2026", provider="test",
        usage={"prompt_tokens": 100, "completion_tokens": 50, "cost": cost},
        provider_cost_usd=cost, latency_ms=123, response_id="resp-1",
    )


def test_jev_low_confidence_hard_reject_escalates():
    decision = make_jev(triage="HARD_REJECT", confidence=0.5, obvious_hard_requirement_gap=True)
    safe = apply_jev_safety(decision, settings())
    assert safe.overall_triage == "ESCALATE"
    assert "hard_reject_safety_escalation" in safe.risk_flags


def test_jev_partial_provider_failure_escalates_only_failed_job(config_v2):
    first, second = make_job(job_id="job-1"), make_job("AI Operations", "job-2")
    completion = decisions_completion(make_jev(first.job_id, triage="SHORTLIST"))
    provider = FakeDecisionsProvider(completion, fail_job_ids={second.job_id})
    result = JevClassifier(provider, settings()).classify([first, second], config_v2)  # type: ignore[arg-type]
    by_id = {item.decision.job_id: item.decision for item in result.decisions}
    assert result.request_count == 2
    assert by_id[first.job_id].overall_triage == "SHORTLIST"
    assert by_id[second.job_id].overall_triage == "ESCALATE"
    assert len(result.errors) == 1


def test_deepseek_provider_failure_routes_to_gpt(config_v2):
    provider = FakeStructuredProvider(AIProviderError("outage", retryable=True))
    result = DeepSeekAssessor(provider, settings(deepseek_matching_enabled=True)).assess([make_job()], config_v2)  # type: ignore[arg-type]
    assert result.decisions[0].decision.recommended_route == "GPT_ESCALATION"
    assert result.errors


def test_shadow_persistence_is_separate_from_job_status(tmp_path: Path, config_v2, monkeypatch):
    from src.ai import shadow
    from src.pipeline.filters import apply_filters

    job = apply_filters(make_job(), config_v2)
    store = JobStore(tmp_path / "jobs.db")
    store.upsert(job, config_v2.config_version)
    provider = FakeDecisionsProvider(decisions_completion(make_jev(job.job_id)))
    monkeypatch.setattr(shadow, "OpenRouterDecisionsProvider", lambda *args, **kwargs: provider)
    stats, warnings = shadow.run_shadow_layers([job], config_v2, store, "shadow-test", settings())
    row = store.conn.execute("SELECT filter_result, career_track FROM jobs WHERE job_id=?", (job.job_id,)).fetchone()
    decision = store.conn.execute("SELECT layer, shadow_mode, provider_cost_usd FROM ai_decisions").fetchone()
    store.close()
    assert stats["jev_records"] == 1 and stats["jev_provider_cost"] == 0.001
    assert warnings == []
    assert row["filter_result"] == "candidate" and row["career_track"] == "tech_implementation"
    assert dict(decision) == {"layer": "jev", "shadow_mode": 1, "provider_cost_usd": 0.001}


def test_ai_decision_persistence_is_idempotent(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    kwargs = dict(
        run_id="run", job_id="job", layer="jev", model_provider="openrouter", model_name="model",
        model_version="v1", prompt_version="p1", schema_version="s1", input_hash="hash",
        decision={"overall_triage": "ESCALATE"}, confidence=0.4, latency_ms=10,
        usage={"cost": 0.001}, provider_cost_usd=0.001, shadow_mode=True, error=None,
    )
    store.record_ai_decision(**kwargs)
    kwargs["decision"] = {"overall_triage": "SHORTLIST"}
    store.record_ai_decision(**kwargs)
    row = store.conn.execute("SELECT COUNT(*), decision_json FROM ai_decisions").fetchone()
    calls = store.conn.execute("SELECT COUNT(*) FROM ai_calls").fetchone()[0]
    store.close()
    assert row[0] == 1
    assert calls == 2
    assert "SHORTLIST" in row[1]


def test_deterministic_jev_router_has_three_clear_paths():
    shortlist = route_from_evidence(make_jev(), settings())
    blocked = route_from_evidence(make_jev(obvious_location_reject=True, evidence_probabilities={"obvious_location_reject": 0.99}), settings())
    unknown = route_from_evidence(make_jev(career_level="unknown", career_track="unknown", role_family="unknown"), settings())
    assert shortlist.overall_triage == "SHORTLIST"
    assert blocked.overall_triage == "HARD_REJECT"
    assert unknown.overall_triage == "ESCALATE"


class FakeActiveJev:
    def __init__(self, *_args, **_kwargs):
        pass

    def classify(self, jobs, *_args, **_kwargs):
        decisions = []
        for job in jobs:
            route = "HARD_REJECT" if job.title.startswith("Admin") else "SHORTLIST"
            decision = make_jev(job.job_id, triage=route, confidence=0.95)
            decisions.append(DecisionEnvelope(decision=decision, input_hash=job.job_id, model_name="jev", model_provider="test"))
        return LayerRun(decisions=decisions, request_count=len(decisions))


class FakeActiveDeepSeek:
    def __init__(self, *_args, **_kwargs):
        pass

    def assess(self, jobs, *_args, **_kwargs):
        decisions = []
        for job in jobs:
            decision = DeepSeekAssessment(
                job_id=job.job_id, career_track="tech_implementation", career_level="target_hbo",
                professional_fit="strong", project_evidence_fit="strong", realistic_stretch="moderate",
                critical_gaps=[], preferred_gaps=[], location_fit="remote_global_confirmed", salary_fit="unknown",
                career_growth="strong", technical_growth="strong", region_strategic_value="medium",
                recommended_route="GPT_ESCALATION", confidence=0.85, escalate_to_gpt56=True, rationale="test",
            )
            decisions.append(DecisionEnvelope(decision=decision, input_hash=job.job_id, model_name="deepseek", model_provider="test"))
        return LayerRun(decisions=decisions, request_count=len(decisions))


def test_active_pipeline_routes_and_preserves_explicit_outcomes(tmp_path: Path, config_v2, monkeypatch):
    from src.ai import production

    jobs = [make_job("Administratief Medewerker", "bad"), make_job("Implementation Specialist", "good")]
    store = JobStore(tmp_path / "jobs.db")
    monkeypatch.setattr(production, "JevClassifier", FakeActiveJev)
    monkeypatch.setattr(production, "DeepSeekAssessor", FakeActiveDeepSeek)
    result = production.run_production_layers(
        jobs, config_v2, store, "active-test", settings(jev_shadow_mode=False, deepseek_matching_enabled=True, deepseek_shadow_mode=False)
    )
    store.close()
    assert [job.job_id for job in result.finalists] == [jobs[1].job_id]
    assert result.outcomes[jobs[0].job_id][1] == "jev_reject"
    assert result.outcomes[jobs[1].job_id][1] == "gpt_escalation"
    assert result.updated_jobs[jobs[0].job_id].filter_result == "jev_reject"
    assert result.updated_jobs[jobs[1].job_id].filter_result == "candidate"
