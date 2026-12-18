from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CareerTrack = Literal["tech_implementation", "digital_process_business_ops", "public_sector_digital_process", "unknown"]
CareerLevel = Literal["below_target", "target_hbo", "stretch_hbo", "too_senior", "unknown"]
RemoteScope = Literal["remote_from_nl", "remote_eu", "remote_global", "hybrid", "onsite", "unknown"]
WorkLocationFit = Literal[
    "remote_from_nl_confirmed", "remote_eu_confirmed", "remote_global_confirmed", "hybrid_0_1_day",
    "hybrid_2_days", "region_relocation_possible", "unclear", "incompatible",
]
EmployerGeo = Literal["netherlands", "europe", "target_region", "international_other", "unknown"]
RegionStrategicValue = Literal["high", "medium", "none"]
SalarySignal = Literal["below_floor", "meets_floor", "above_floor", "unknown"]
EvidenceMatch = Literal["none", "weak", "moderate", "strong", "unknown"]
Triage = Literal["SHORTLIST", "ESCALATE", "HARD_REJECT"]
OfficeRequirement = Literal[
    "fully_remote", "optional_office", "<=1_day_week", "2_days_week", "3plus_days_week", "fully_onsite", "unknown"
]
DeepSeekRoute = Literal["REJECT", "SHORTLIST", "GPT_ESCALATION"]


class JevDecision(BaseModel):
    job_id: str
    career_track: CareerTrack
    career_level: CareerLevel
    role_family: str
    seniority: str
    remote_scope: RemoteScope
    work_location_fit: WorkLocationFit
    office_requirement: OfficeRequirement
    employer_geo: EmployerGeo
    region_strategic_value: RegionStrategicValue
    salary_signal: SalarySignal
    employment_type: str
    professional_experience_match: EvidenceMatch
    project_evidence_relevance: EvidenceMatch
    implementation_relevance: EvidenceMatch
    onboarding_relevance: EvidenceMatch
    process_relevance: EvidenceMatch
    digital_transformation_relevance: EvidenceMatch
    public_sector_relevance: EvidenceMatch
    automation_relevance: EvidenceMatch
    customer_facing_relevance: EvidenceMatch
    technical_depth: EvidenceMatch
    nl_eu_eligibility: EvidenceMatch
    software_engineering_depth: EvidenceMatch
    sales_call_center_signal: EvidenceMatch
    mandatory_qualification_gap: EvidenceMatch
    professional_requirement_gap: EvidenceMatch
    obvious_location_reject: bool
    obvious_seniority_reject: bool
    obvious_salary_reject: bool
    obvious_career_level_reject: bool
    obvious_hard_requirement_gap: bool
    overall_triage: Triage
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    risk_flags: list[str]
    evidence_probabilities: dict[str, float] = Field(default_factory=dict)
    routing_version: str = "jev-deterministic-v1"

    model_config = ConfigDict(extra="forbid")


class DeepSeekAssessment(BaseModel):
    job_id: str
    career_track: CareerTrack
    career_level: CareerLevel
    professional_fit: EvidenceMatch
    project_evidence_fit: EvidenceMatch
    realistic_stretch: EvidenceMatch
    critical_gaps: list[str]
    preferred_gaps: list[str]
    location_fit: WorkLocationFit
    salary_fit: SalarySignal
    career_growth: EvidenceMatch
    technical_growth: EvidenceMatch
    region_strategic_value: RegionStrategicValue
    recommended_route: DeepSeekRoute
    confidence: float = Field(ge=0.0, le=1.0)
    escalate_to_gpt56: bool
    rationale: str

    model_config = ConfigDict(extra="forbid")


def schema_for(model: type[BaseModel], name: str) -> dict[str, Any]:
    return {"name": name, "strict": True, "schema": model.model_json_schema()}
