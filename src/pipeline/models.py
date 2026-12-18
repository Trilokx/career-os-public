from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

RemoteType = Literal["remote", "country_locked", "region_locked", "multi_country", "worldwide", "unknown", "onsite", "hybrid"]
CareerTrack = Literal["tech_implementation", "digital_process_business_ops", "public_sector_digital_process", "commercial_b2b", "unknown"]
CareerLevel = Literal["below_target", "target_hbo", "stretch_hbo", "too_senior", "unknown"]
OfficeRequirement = Literal[
    "fully_remote", "optional_office", "<=1_day_week", "2_days_week", "3_days_week", "3plus_days_week", "fully_onsite", "unknown"
]
WorkLocationFit = Literal[
    "remote_from_nl_confirmed", "remote_eu_confirmed", "remote_global_confirmed", "hybrid_0_1_day",
    "hybrid_2_days", "hybrid_3_days", "region_relocation_possible", "unclear", "incompatible",
]
EmployerGeo = Literal["netherlands", "europe", "target_region", "international_other", "unknown"]
RegionStrategicValue = Literal["high", "medium", "none"]
SalarySignal = Literal["below_floor", "meets_floor", "above_floor", "unknown"]
# Discovery source label for Dutch public-sector portals.
GOVERNMENT_SOURCE = "government-nl"
# Dutch employers reached directly (career-site APIs); on-site Dutch roles like government ones.
EMPLOYER_SOURCE = "employer-nl"
DUTCH_SOURCES = {GOVERNMENT_SOURCE, EMPLOYER_SOURCE}
# Minimum office days implied by each office-requirement category.
OFFICE_DAYS = {"<=1_day_week": 1, "2_days_week": 2, "3_days_week": 3, "3plus_days_week": 4, "fully_onsite": 5}


class NormalizedJob(BaseModel):
    job_id: str
    canonical_url: str
    apply_url: str | None = None
    source: str
    ats_provider: str
    company: str
    title: str
    description: str = ""
    location_raw: str = ""
    country: str | None = None
    region: str | None = None
    remote_type: RemoteType = "unknown"
    commute_minutes: int | None = None
    remote_evidence: list[str] = Field(default_factory=list)
    timezone_text: str | None = None
    employment_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    published_at: str | None = None
    updated_at: str | None = None
    discovered_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    source_job_id: str | None = None
    company_careers_url: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
    relevance_score: float = 0.0
    priority_score: float = 0.0
    ranking_components: dict[str, float] = Field(default_factory=dict)
    career_track: CareerTrack = "unknown"
    career_level: CareerLevel = "unknown"
    office_requirement: OfficeRequirement = "unknown"
    work_location_fit: WorkLocationFit = "unclear"
    employer_geo: EmployerGeo = "unknown"
    region_strategic_value: RegionStrategicValue = "none"
    salary_signal: SalarySignal = "unknown"
    classification_reasons: list[str] = Field(default_factory=list)
    # Mission fit (src/pipeline/mission.py): 0-100, the route to the target region, the role family, and why / what is missing.
    mission_score: float | None = None
    mission_route: str | None = None
    mission_family: str | None = None
    mission_reasons: list[str] = Field(default_factory=list)
    mission_gaps: list[str] = Field(default_factory=list)
    training: bool = False
    pipeline_outcome: str = "pending"
    ai_route: str | None = None
    filter_result: str = "pending"
    filter_reason: str | None = None
