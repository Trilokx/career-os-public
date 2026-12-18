from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Iterable

from src.config.models import JobSearchConfig
from src.pipeline.models import NormalizedJob

from src.pipeline.filters import work_areas as _work_areas

from .contracts import DecisionEnvelope, LayerRun
from .decisions import DecisionsCompletion, OpenRouterDecisionsProvider
from .models import JevDecision
from .provider import AIProviderError
from .settings import AISettings

JEV_PROMPT_VERSION = "jev-decisions-v4.0.0"
JEV_SCHEMA_VERSION = "decisions-2"
ROUTING_VERSION = "jev-deterministic-v1"
MATCH_VALUES = ["none", "weak", "moderate", "strong", "unknown"]
POSITIVE_MATCHES = {"moderate", "strong"}
BLOCKER_FIELDS = (
    "obvious_location_reject", "obvious_seniority_reject", "obvious_salary_reject",
    "obvious_career_level_reject", "obvious_hard_requirement_gap",
)
SCORE_FIELDS = (
    "professional_experience_match", "project_evidence_relevance", "implementation_relevance",
    "onboarding_relevance", "process_relevance", "digital_transformation_relevance",
    "public_sector_relevance", "automation_relevance", "customer_facing_relevance", "technical_depth",
    "nl_eu_eligibility", "software_engineering_depth", "sales_call_center_signal",
    "mandatory_qualification_gap", "professional_requirement_gap",
)


def _json_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def _candidate_profile(config: JobSearchConfig) -> dict[str, Any]:
    if config.candidate_profile is None:
        return {"positioning": "not configured", "professional_experience_summary": [],
                "project_evidence_summary": [], "do_not_claim": ["do not infer paid experience from projects"]}
    return config.candidate_profile.model_dump(mode="json")


def _criteria(config: JobSearchConfig) -> dict[str, Any]:
    return {
        "career_strategy": config.career_strategy.model_dump(mode="json"),
        "career_tracks": config.career_tracks.model_dump(mode="json") if config.career_tracks else None,
        "career_level": config.career_level.model_dump(mode="json"),
        "location": config.location.model_dump(mode="json"),
        "netherlands_focus": config.netherlands_focus.model_dump(mode="json") if config.netherlands_focus else None,
        "international": config.international.model_dump(mode="json") if config.international else None,
        "target_region": config.target_region.model_dump(mode="json") if config.target_region else None,
        "salary_floor": config.preferences.salary_hard_floor,
        "salary_currency": getattr(config.preferences, "salary_currency", "EUR"),
        "preferences": config.preferences.model_dump(mode="json"),
        "exclude_roles": config.exclude_roles,
        "work_areas": sorted(_work_areas(config)),
    }


def _job_payload(job: NormalizedJob) -> dict[str, Any]:
    return {
        "job_id": job.job_id, "company": job.company, "title": job.title,
        "description": job.description[:6000], "location_raw": job.location_raw,
        "country": job.country, "remote_type": job.remote_type, "remote_evidence": job.remote_evidence,
        "employment_type": job.employment_type, "salary_min": job.salary_min,
        "salary_max": job.salary_max, "salary_currency": job.salary_currency, "published_at": job.published_at,
        "deterministic_classification": {
            "career_track": job.career_track, "career_level": job.career_level,
            "office_requirement": job.office_requirement, "work_location_fit": job.work_location_fit,
            "employer_geo": job.employer_geo, "region_strategic_value": job.region_strategic_value,
            "salary_signal": job.salary_signal,
        },
    }


def _choice_q(text: str, criteria: dict[str, str]) -> dict[str, Any]:
    return {"type": "choice", "instructions": text, "criteria": criteria}


def _score_q(text: str) -> dict[str, Any]:
    # An ordered scale only: "unknown" is not a level above "strong" and must not pull scores up.
    return {"type": "score", "instructions": text, "criteria": MATCH_VALUES[:4]}


# Precise yes/no questions about hard requirements. Jev answers factual questions like these far more reliably than a
# holistic "is it worth it"; any one of them answered yes with high probability rules the vacancy out.
BLOCKERS = {
    "block_language": ("Does this vacancy require fluency in a language other than Dutch or English? Answer no when another "
                       "language is only a plus, an advantage or nice to have."),
    "block_experience": ("Does this vacancy require three or more years of paid experience in this specific kind of role or field "
                         "(for example customer success, business development, sales, account management, functional application "
                         "management, implementation, data or risk)? General work experience or a degree does not count."),
    "block_seniority": "Is this a senior, lead, head-of or manager position, or does the role include managing a team of people?",
    "block_qualification": ("Does this vacancy require a specialist qualification or domain expertise that the candidate profile "
                            "clearly lacks, such as a legal, financial, medical, engineering, security or specific software "
                            "certification or expertise (for example SAP, IAM or a regulated licence)?"),
}

FIT_LEVELS = ["clearly unsuitable", "weak match", "stretch", "good match", "excellent match"]
WORTH_REVIEWING = (
    "Would a careful career coach tell this candidate to spend time reviewing this vacancy? Answer yes only when all hold: "
    "the role is a realistic next step from the candidate's paid experience (HBO level, not senior, lead or a different profession); "
    "the candidate can legally and practically work it (Netherlands hybrid with at most two office days; remote from the "
    "Netherlands, the EU or anywhere; or the target region when the criteria enable it, remotely or with relocation; not a role "
    "restricted to the US, Canada, Latin America or Asia-Pacific); and no essential requirement such as years "
    "of specific experience, a licence or a language is clearly out of reach. Projects are evidence, not paid experience.")


def _noul_q(text: str) -> dict[str, Any]:
    return {"type": "noul", "instructions": text, "criteria": {"true": "Yes.", "false": "No."}}


def _questions() -> dict[str, dict[str, Any]]:
    return {
        "career_track": _choice_q("Best configured career track.", {
            "tech_implementation": "Implementation, onboarding, customer/SaaS/product/AI operations or technical customer success.",
            "digital_process_business_ops": "Process, business analysis, digital operations, project/PMO, functional application management or improvement.",
            "public_sector_digital_process": "Public-sector digital service, information management, functioneel beheer or government-system implementation.",
            "unknown": "No reliable configured track fit."}),
        "career_level": _choice_q("Realistic level versus HBO next-step work.", {
            "below_target": "Administrative, repetitive front/back office, generic customer service or routine Burgerzaken.",
            "target_hbo": "HBO-level process, digital, implementation or coordination responsibility.",
            "stretch_hbo": "Realistic HBO stretch role.", "too_senior": "Director/head/VP or clearly beyond evidence.",
            "unknown": "Insufficient content."}),
        "role_family": _choice_q("Closest role family.", {
            "implementation": "Implementation or rollout.", "onboarding": "Customer/technical onboarding.",
            "customer_operations": "Customer operations with coordination/analytical work.", "saas_operations": "SaaS operations.",
            "product_operations": "Product operations.", "digital_operations": "Digital operations.",
            "business_process": "Business process analysis or improvement.", "project_pmo": "Project coordination or PMO.",
            "functional_application_management": "Functioneel beheer or application management.",
            "public_sector_digital": "Public-sector digital transformation.", "ai_automation": "AI workflow automation or AI operations.",
            "other": "Other professional family.", "unknown": "Unknown."}),
        "seniority": _choice_q("Vacancy seniority.", {
            "junior": "Junior/entry.", "medior": "Medior.", "senior": "Senior/multi-year specialist.",
            "lead": "Lead/manager/head-level.", "unknown": "Unknown."}),
        "remote_scope": _choice_q("Actual work-location scope.", {
            "remote_from_nl": "Remote and compatible with Netherlands residence.", "remote_eu": "EU/Europe/EMEA remote.",
            "remote_global": "Worldwide/work-from-anywhere.", "hybrid": "Hybrid with office time.",
            "onsite": "Fully onsite.", "unknown": "Unknown/ambiguous."}),
        "work_location_fit": _choice_q("Location fit for this candidate.", {
            "remote_from_nl_confirmed": "Confirmed remote from Netherlands.", "remote_eu_confirmed": "Confirmed EU/Europe remote.",
            "remote_global_confirmed": "Confirmed global remote.", "hybrid_0_1_day": "Hybrid 0-1 office day.",
            "hybrid_2_days": "Hybrid 2 office days, conditional.", "region_relocation_possible": "Pathway to the target region plausible.",
            "unclear": "Insufficient evidence.", "incompatible": "3+ office days or fully onsite."}),
        "office_requirement": _choice_q("Explicit office requirement.", {
            "fully_remote": "No required office days.", "optional_office": "Office optional.",
            "<=1_day_week": "At most one office day.", "2_days_week": "Two office days.",
            "3plus_days_week": "Three or more office days.", "fully_onsite": "Fully onsite.", "unknown": "Unclear."}),
        "employer_geo": _choice_q("Employer geography signal.", {
            "netherlands": "Netherlands.", "europe": "Europe/EU.", "target_region": "Target-region presence.",
            "international_other": "Other international.", "unknown": "Unknown."}),
        "region_strategic_value": _choice_q("Future strategic value of the target region.", {
            "high": "Direct target-region work or strong network value.", "medium": "Plausibly builds experience relevant to the target region.",
            "none": "No strategic value."}),
        "salary_signal": _choice_q("Salary signal from explicit evidence only.", {
            "below_floor": "Definitively below floor.", "meets_floor": "At floor.",
            "above_floor": "Above floor.", "unknown": "Unknown or not comparable."}),
        "employment_type": _choice_q("Employment model.", {
            "full_time": "Direct full-time.", "contractor": "Independent contractor.",
            "eor": "EOR.", "part_time": "Part-time.", "unknown": "Unknown."}),
        **{field: _score_q(f"Assess {field.replace('_', ' ')} from the supplied evidence.") for field in SCORE_FIELDS},
        **{field: _noul_q(f"Is there high-confidence evidence for {field.replace('_', ' ')}?") for field in BLOCKER_FIELDS},
        "worth_reviewing": _noul_q(WORTH_REVIEWING),
        **{key: _noul_q(text) for key, text in BLOCKERS.items()},
        "overall_fit": {"type": "score", "instructions": "Overall fit of this vacancy for this candidate.", "criteria": FIT_LEVELS},
    }


def _fallback(job: NormalizedJob, reason: str) -> JevDecision:
    return JevDecision(
        job_id=job.job_id, career_track="unknown", career_level="unknown", role_family="unknown",
        seniority="unknown", remote_scope="unknown", work_location_fit="unclear", office_requirement="unknown",
        employer_geo="unknown", region_strategic_value="none", salary_signal="unknown",
        employment_type=job.employment_type or "unknown", professional_experience_match="unknown",
        project_evidence_relevance="unknown", implementation_relevance="unknown", onboarding_relevance="unknown",
        process_relevance="unknown", digital_transformation_relevance="unknown", public_sector_relevance="unknown",
        automation_relevance="unknown", customer_facing_relevance="unknown", technical_depth="unknown",
        nl_eu_eligibility="unknown", software_engineering_depth="unknown", sales_call_center_signal="unknown",
        mandatory_qualification_gap="unknown", professional_requirement_gap="unknown",
        obvious_location_reject=False, obvious_seniority_reject=False, obvious_salary_reject=False,
        obvious_career_level_reject=False, obvious_hard_requirement_gap=False, overall_triage="ESCALATE",
        confidence=0.0, rationale=reason, risk_flags=["fail_safe_escalation"],
        evidence_probabilities={}, routing_version=ROUTING_VERSION)


def _choice(answers: dict[str, dict[str, Any]], key: str, allowed: set[str], default: str = "unknown") -> tuple[str, float]:
    value = answers.get(key)
    if not isinstance(value, dict):
        return default, 0.0
    choice = str(value.get("choice", default))
    return (choice if choice in allowed else default), float(value.get("confidence", 0.0) or 0.0)


def _score(answers: dict[str, dict[str, Any]], key: str) -> tuple[str, float]:
    value = answers.get(key)
    if not isinstance(value, dict):
        return "unknown", 0.0
    try:
        index = int(round(float(value["score"])))
    except (KeyError, TypeError, ValueError):
        return "unknown", 0.0
    return MATCH_VALUES[max(0, min(3, index))], float(value.get("confidence", 0.0) or 0.0)


def _noul(answers: dict[str, dict[str, Any]], key: str) -> tuple[bool, float | None]:
    value = answers.get(key)
    if not isinstance(value, dict):
        return False, None
    try:
        probability = float(value.get("noul", value.get("probability")))
    except (TypeError, ValueError):
        return False, None
    return probability >= 0.5, probability


def route_from_evidence(decision: JevDecision, settings: AISettings) -> JevDecision:
    probabilities = decision.evidence_probabilities
    blockers: list[str] = []
    for field in BLOCKER_FIELDS:
        value = probabilities.get(field)
        if value is not None and value >= settings.jev_hard_reject_min_probability:
            blockers.append(field)
    if decision.office_requirement in {"3plus_days_week", "fully_onsite"} and probabilities.get("office_requirement_confidence", 0) >= 0.90:
        blockers.append("office_requirement")
    if decision.career_level == "too_senior" and probabilities.get("career_level_confidence", 0) >= 0.75:
        blockers.append("career_level_too_senior")
    if decision.career_level == "below_target" and probabilities.get("career_level_confidence", 0) >= 0.75:
        blockers.append("career_level_below_target")
    if decision.software_engineering_depth == "strong" and decision.professional_requirement_gap == "strong" and probabilities.get("obvious_hard_requirement_gap", 0) >= 0.75:
        blockers.append("heavy_software_engineering")
    if decision.sales_call_center_signal == "strong" and probabilities.get("obvious_hard_requirement_gap", 0) >= 0.75:
        blockers.append("sales_call_center")
    if blockers:
        confidence = max([probabilities.get(item, 0) for item in blockers] or [0.90])
        return decision.model_copy(update={"overall_triage": "HARD_REJECT", "confidence": min(0.99, max(0.90, confidence)),
            "rationale": f"deterministic blockers={sorted(set(blockers))}",
            "risk_flags": sorted(set(decision.risk_flags + blockers))})
    # A hard requirement the candidate clearly misses rules the vacancy out, whatever the overall impression.
    # Seniority needs near-certainty: "lead" roles that GPT still calls a stretch scored 0.93-0.94 in calibration.
    limits = {key: settings.jev_block_seniority_at if key == "block_seniority" else settings.jev_block_at for key in BLOCKERS}
    hits = {key: probabilities[key] for key in BLOCKERS if probabilities.get(key, 0) >= limits[key]}
    if hits:
        worst = max(hits, key=hits.get)
        return decision.model_copy(update={"overall_triage": "HARD_REJECT", "confidence": min(0.99, max(0.90, hits[worst])),
            "rationale": f"blocked by {worst} p={hits[worst]:.2f}", "risk_flags": sorted(set(decision.risk_flags + list(hits)))})
    # The direct question decides when it is answered: a clear "no" rejects, a clear "yes" with a good fit shortlists.
    worth = probabilities.get("worth_reviewing")
    fit = probabilities.get("overall_fit")
    if worth is not None and worth <= settings.jev_reject_below:
        return decision.model_copy(update={"overall_triage": "HARD_REJECT", "confidence": min(0.99, max(0.90, 1 - worth)),
            "rationale": f"not worth reviewing p={worth:.2f} fit={fit}", "risk_flags": sorted(set(decision.risk_flags + ["not_worth_reviewing"]))})
    if worth is not None and worth >= settings.jev_shortlist_min_probability and (fit is None or fit >= 2.0):
        return decision.model_copy(update={"overall_triage": "SHORTLIST", "confidence": min(0.95, worth),
            "rationale": f"worth reviewing p={worth:.2f} fit={fit}", "risk_flags": sorted(set(decision.risk_flags))})
    if worth is not None:  # answered but in between: let the full assessment decide
        return decision.model_copy(update={"overall_triage": "ESCALATE", "confidence": 0.5,
            "rationale": f"in between p={worth:.2f} fit={fit}", "risk_flags": sorted(set(decision.risk_flags + ["deterministic_escalation"]))})
    positive = [field for field in (
        "professional_experience_match", "project_evidence_relevance", "implementation_relevance",
        "onboarding_relevance", "process_relevance", "digital_transformation_relevance",
        "public_sector_relevance", "automation_relevance", "customer_facing_relevance", "technical_depth",
    ) if getattr(decision, field) in POSITIVE_MATCHES]
    location_ok = decision.work_location_fit in {"remote_from_nl_confirmed", "remote_eu_confirmed", "remote_global_confirmed", "hybrid_0_1_day", "hybrid_2_days", "region_relocation_possible"}
    level_ok = decision.career_level in {"target_hbo", "stretch_hbo"}
    role_ok = decision.role_family not in {"unknown", "other"} and decision.career_track != "unknown"
    if location_ok and level_ok and role_ok and len(positive) >= 2:
        return decision.model_copy(update={"overall_triage": "SHORTLIST", "confidence": min(0.95, 0.70 + 0.05 * len(positive)),
            "rationale": f"deterministic shortlist positive={positive}", "risk_flags": sorted(set(decision.risk_flags))})
    return decision.model_copy(update={"overall_triage": "ESCALATE", "confidence": min(0.75, 0.35 + 0.05 * len(positive)),
        "rationale": f"deterministic escalate positive={positive} level_ok={level_ok} location_ok={location_ok} role_ok={role_ok}",
        "risk_flags": sorted(set(decision.risk_flags + ["deterministic_escalation"]))})


def apply_jev_safety(decision: JevDecision, settings: AISettings) -> JevDecision:
    if decision.overall_triage == "HARD_REJECT" and decision.confidence < 0.90:
        return decision.model_copy(update={"overall_triage": "ESCALATE",
            "rationale": decision.rationale + " | safety: hard reject confidence below threshold",
            "risk_flags": sorted(set(decision.risk_flags + ["hard_reject_safety_escalation"]))})
    return decision


def _from_decisions(job: NormalizedJob, completion: DecisionsCompletion) -> JevDecision:
    answers = completion.answers
    probabilities: dict[str, float] = {}
    obvious: dict[str, bool] = {}
    risks: list[str] = []
    for field in BLOCKER_FIELDS:
        value, probability = _noul(answers, field)
        obvious[field] = value
        if probability is not None:
            probabilities[field] = probability
        if probability is None or 0.35 <= probability <= 0.65:
            risks.append(f"ambiguous_{field}")
    choices = {
        "career_track": {"tech_implementation", "digital_process_business_ops", "public_sector_digital_process", "unknown"},
        "career_level": {"below_target", "target_hbo", "stretch_hbo", "too_senior", "unknown"},
        "role_family": {"implementation", "onboarding", "customer_operations", "saas_operations", "product_operations", "digital_operations", "business_process", "project_pmo", "functional_application_management", "public_sector_digital", "ai_automation", "other", "unknown"},
        "seniority": {"junior", "medior", "senior", "lead", "unknown"},
        "remote_scope": {"remote_from_nl", "remote_eu", "remote_global", "hybrid", "onsite", "unknown"},
        "work_location_fit": {"remote_from_nl_confirmed", "remote_eu_confirmed", "remote_global_confirmed", "hybrid_0_1_day", "hybrid_2_days", "region_relocation_possible", "unclear", "incompatible"},
        "office_requirement": {"fully_remote", "optional_office", "<=1_day_week", "2_days_week", "3plus_days_week", "fully_onsite", "unknown"},
        "employer_geo": {"netherlands", "europe", "target_region", "international_other", "unknown"},
        "region_strategic_value": {"high", "medium", "none"},
        "salary_signal": {"below_floor", "meets_floor", "above_floor", "unknown"},
        "employment_type": {"full_time", "contractor", "eor", "part_time", "unknown"},
    }
    chosen: dict[str, str] = {}
    for field, allowed in choices.items():
        default = job.employment_type or "unknown" if field == "employment_type" else "unknown"
        chosen[field], confidence = _choice(answers, field, allowed, default)
        probabilities[f"{field}_confidence"] = confidence
    scores: dict[str, str] = {}
    for field in SCORE_FIELDS:
        scores[field], confidence = _score(answers, field)
        probabilities[f"{field}_confidence"] = confidence
    for key in BLOCKERS:
        _, probability = _noul(answers, key)
        if probability is not None:
            probabilities[key] = probability
    _, worth = _noul(answers, "worth_reviewing")
    if worth is not None:
        probabilities["worth_reviewing"] = worth
    fit = answers.get("overall_fit")
    if isinstance(fit, dict) and isinstance(fit.get("score"), (int, float)):
        probabilities["overall_fit"] = float(fit["score"])  # 0 = clearly unsuitable ... 4 = excellent
    if chosen["work_location_fit"] == "unclear":
        deterministic_fit = None
        if job.remote_type == "worldwide":
            deterministic_fit = "remote_global_confirmed"
        elif job.remote_type == "multi_country":
            deterministic_fit = "remote_eu_confirmed"
        elif job.remote_type == "remote" and scores["nl_eu_eligibility"] in POSITIVE_MATCHES:
            deterministic_fit = "remote_from_nl_confirmed"
        elif job.remote_type == "hybrid" and chosen["office_requirement"] in {"fully_remote", "optional_office", "<=1_day_week"}:
            deterministic_fit = "hybrid_0_1_day"
        elif job.remote_type == "hybrid" and chosen["office_requirement"] == "2_days_week":
            deterministic_fit = "hybrid_2_days"
        if deterministic_fit:
            chosen["work_location_fit"] = deterministic_fit
    decision = JevDecision(
        job_id=job.job_id, **chosen,
        professional_experience_match=scores["professional_experience_match"],
        project_evidence_relevance=scores["project_evidence_relevance"],
        implementation_relevance=scores["implementation_relevance"], onboarding_relevance=scores["onboarding_relevance"],
        process_relevance=scores["process_relevance"], digital_transformation_relevance=scores["digital_transformation_relevance"],
        public_sector_relevance=scores["public_sector_relevance"], automation_relevance=scores["automation_relevance"],
        customer_facing_relevance=scores["customer_facing_relevance"], technical_depth=scores["technical_depth"],
        nl_eu_eligibility=scores["nl_eu_eligibility"], software_engineering_depth=scores["software_engineering_depth"],
        sales_call_center_signal=scores["sales_call_center_signal"], mandatory_qualification_gap=scores["mandatory_qualification_gap"],
        professional_requirement_gap=scores["professional_requirement_gap"],
        obvious_location_reject=obvious["obvious_location_reject"], obvious_seniority_reject=obvious["obvious_seniority_reject"],
        obvious_salary_reject=obvious["obvious_salary_reject"], obvious_career_level_reject=obvious["obvious_career_level_reject"],
        obvious_hard_requirement_gap=obvious["obvious_hard_requirement_gap"], overall_triage="ESCALATE",
        confidence=0.0, rationale="pending deterministic routing", risk_flags=risks,
        evidence_probabilities=probabilities, routing_version=ROUTING_VERSION)
    return decision


class JevClassifier:
    def __init__(self, provider: OpenRouterDecisionsProvider, settings: AISettings) -> None:
        self.provider = provider
        self.settings = settings

    def classify(self, jobs: Iterable[NormalizedJob], config: JobSearchConfig, run_id: str | None = None,
                 cache: Callable[[str, str], dict[str, Any] | None] | None = None) -> LayerRun:
        """Decide every job. `cache(job_id, input_hash)` returns an earlier decision on identical input, which is reused for free."""
        items = list(jobs)
        result = LayerRun()
        profile = _candidate_profile(config)
        criteria = _criteria(config)
        questions = _questions()

        prepared = []
        for job in items:
            state = {"candidate_profile": profile, "criteria": criteria, "job": _job_payload(job)}
            prepared.append((job, state, _json_hash({"state": state, "prompt": JEV_PROMPT_VERSION, "schema": JEV_SCHEMA_VERSION})))
        # Cache lookups stay on this thread (the store is SQLite); only new decisions go to the pool.
        cached = {}
        for job, _state, input_hash in prepared:
            if cache and (earlier := cache(job.job_id, input_hash)):
                cached[job.job_id] = DecisionEnvelope(decision=JevDecision.model_validate(earlier), input_hash=input_hash,
                                                      model_name=self.settings.jev_model, model_provider="openrouter", usage={"cached": True})

        stop = threading.Event()
        fatal: list[str] = []

        def classify_one(item: tuple[NormalizedJob, dict[str, Any], str]) -> DecisionEnvelope:
            job, state, input_hash = item
            if job.job_id in cached:
                return cached[job.job_id]
            if stop.is_set():
                # The key is dead: do not send hundreds of requests that will all fail the same way.
                return DecisionEnvelope(decision=_fallback(job, "skipped: AI key rejected"), input_hash=input_hash,
                    model_name=self.settings.jev_model, model_provider="openrouter", error="skipped after key failure")
            try:
                completion = self.provider.decide(model=self.settings.jev_model, state=state, questions=questions,
                    session_id=run_id, trace={"trace_name": "job-radar-jev", "generation_name": job.job_id})
                decision = apply_jev_safety(route_from_evidence(_from_decisions(job, completion), self.settings), self.settings)
                return DecisionEnvelope(decision=decision, input_hash=input_hash, model_name=self.settings.jev_model,
                    model_provider="openrouter", model_version=completion.model_version, usage=completion.usage,
                    provider_cost_usd=completion.provider_cost_usd, latency_ms=completion.latency_ms)
            except (AIProviderError, ValueError, TypeError, KeyError) as exc:
                if isinstance(exc, AIProviderError) and exc.auth_failure:
                    stop.set()
                    fatal.append(str(exc))
                message = f"jev: {type(exc).__name__}: {exc}"
                return DecisionEnvelope(decision=_fallback(job, f"provider failure; escalated safely: {type(exc).__name__}"),
                    input_hash=input_hash, model_name=self.settings.jev_model, model_provider="openrouter", error=message)

        with ThreadPoolExecutor(max_workers=self.settings.jev_batch_size) as pool:
            envelopes = list(pool.map(classify_one, prepared))
        result.decisions = envelopes
        result.request_count = len(envelopes)
        result.errors = [item.error for item in envelopes if item.error and item.error != "skipped after key failure"]
        result.fatal = fatal[0] if fatal else None
        return result
