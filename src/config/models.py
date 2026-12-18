from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Roles(BaseModel):
    primary: list[str]
    secondary: list[str]
    domains: list[str]


class CareerTrackConfig(BaseModel):
    weight: float = Field(default=0.0, ge=0.0, le=1.0)
    titles: list[str] = Field(default_factory=list)
    query_families: list[str] = Field(default_factory=list)
    growth_dimensions: list[str] = Field(default_factory=list)
    model_config = ConfigDict(extra="allow")


class CareerTracks(BaseModel):
    tech_implementation: CareerTrackConfig = Field(default_factory=CareerTrackConfig)
    digital_process_business_ops: CareerTrackConfig = Field(default_factory=CareerTrackConfig)
    public_sector_digital_process: CareerTrackConfig = Field(default_factory=CareerTrackConfig)
    commercial_b2b: CareerTrackConfig = Field(default_factory=CareerTrackConfig)
    model_config = ConfigDict(extra="allow")


class CareerStrategy(BaseModel):
    minimum_level: str = "hbo_next_step"
    penalize_career_regression: bool = True
    model_config = ConfigDict(extra="allow")


class CareerLevelConfig(BaseModel):
    reject_below_target: bool = False
    allow_target_hbo: bool = True
    allow_stretch_hbo: bool = True
    reject_too_senior: bool = True
    below_target_signals: list[str] = Field(default_factory=list)
    stretch_signals: list[str] = Field(default_factory=list)
    too_senior_signals: list[str] = Field(default_factory=list)
    # Explicitly required years of experience: at/above penalty lowers rank, at/above reject removes the job.
    experience_penalty_years: int | None = Field(default=None, ge=1)
    experience_reject_years: int | None = Field(default=None, ge=1)
    model_config = ConfigDict(extra="allow")


class HardRequirements(BaseModel):
    fully_remote: bool
    mandatory_office_days: bool
    netherlands_or_eu_applicant_eligible: bool
    accepted_engagement_models: list[str]
    reject_us_only: bool
    official_apply_page_must_be_live: bool
    model_config = ConfigDict(extra="allow")


class NetherlandsFocus(BaseModel):
    primary_regions: list[str] = Field(default_factory=list)
    secondary_regions: list[str] = Field(default_factory=list)
    commute_burden_weight: float = Field(default=1.0, ge=0.0)
    model_config = ConfigDict(extra="allow")


class InternationalConfig(BaseModel):
    remote_from_netherlands: bool = True
    remote_eu: bool = True
    remote_global: bool = True
    model_config = ConfigDict(extra="allow")


class TargetRegionConfig(BaseModel):
    """An optional region the candidate also wants to work in (on site or for an employer based there).

    Everything region-specific is configuration: what the region is called, which country codes and place names
    identify it, which job boards to search and the monthly pay floor in the local currency. Off by default.
    """
    enabled: bool = False
    name: str = "Doelregio"
    country_codes: list[str] = Field(default_factory=list)   # ISO 3166-1 alpha-2, e.g. ["PT"]
    location_terms: list[str] = Field(default_factory=list)  # place names that mark a location inside the region
    nationals_only_terms: list[str] = Field(default_factory=list)  # title phrases for roles reserved for citizens
    indeed_country: str | None = None   # Indeed's country name, e.g. "portugal"
    board_location: str | None = None   # location passed to the job boards; defaults to the region name
    boards: list[str] = Field(default_factory=lambda: ["indeed", "linkedin"])
    currency: str | None = None         # local pay currency, e.g. "EUR"
    salary_floor_month: float | None = None  # net per month in `currency`; empty means no local floor
    strategic_preference: str = "none"
    remote_from_netherlands_preferred: bool = True
    future_relocation_optional: bool = True
    industries: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    model_config = ConfigDict(extra="allow")


class LocationConfig(BaseModel):
    preferred: list[str] = Field(default_factory=list)
    future_location_compatibility: list[str] = Field(default_factory=list)
    reject: list[str] = Field(default_factory=list)
    enforce_hybrid_policy: bool = False
    fully_remote_preferred: bool = True
    hybrid_allowed: bool = True
    ideal_max_office_days_per_week: int = Field(default=1, ge=0, le=7)
    conditional_max_office_days_per_week: int = Field(default=2, ge=0, le=7)
    reject_office_days_per_week_gte: int = Field(default=3, ge=1, le=7)
    # Public-sector roles in the home region may require more office presence than remote-first roles.
    public_sector_reject_office_days_per_week_gte: int | None = Field(default=None, ge=1, le=7)
    # Countries where a non-remote (on-site/hybrid/unspecified) job is reachable; empty means no restriction.
    onsite_countries: list[str] = Field(default_factory=list)
    # Estimated one-way travel from home_base; jobs with at most one office day may travel further.
    home_base: str | None = None
    commute_max_minutes: int | None = Field(default=None, ge=1)
    commute_max_minutes_low_office: int | None = Field(default=None, ge=1)
    commute_minutes_per_km: float = Field(default=1.0, gt=0)
    commute_fixed_minutes: float = Field(default=10.0, ge=0)
    model_config = ConfigDict(extra="allow")


class CandidateProfile(BaseModel):
    positioning: str = ""
    professional_experience_summary: list[str] = Field(default_factory=list)
    project_evidence_summary: list[str] = Field(default_factory=list)
    do_not_claim: list[str] = Field(default_factory=list)
    model_config = ConfigDict(extra="allow")


class Preferences(BaseModel):
    experience_level: list[str]
    employment_preference: list[str]
    salary_hard_floor: float | None = None
    # Languages the candidate works in; a vacancy requiring any other language is rejected. Empty disables the check.
    accepted_languages: list[str] = Field(default_factory=list)
    model_config = ConfigDict(extra="allow")


class ApplicationConfig(BaseModel):
    minimum_chatgpt_fit_score: float | None = None
    maximum_new_jobs_per_notification: int = Field(gt=0, le=100)
    # Jobs outside the Netherlands (employer and location) allowed per daily review batch; None means no cap.
    max_longshots_per_run: int | None = Field(default=None, ge=0)
    model_config = ConfigDict(extra="allow")


class StorageConfig(BaseModel):
    # Destination ids (Drive folders, master CVs). Career OS itself is the only store for vacancies.
    model_config = ConfigDict(extra="allow")


class IntegrationRules(BaseModel):
    personal_criteria_may_not_be_hardcoded_in_mac_service: bool = True
    model_config = ConfigDict(extra="allow")


DEFAULT_ROUTE_WEIGHTS = {
    # Points out of 40 for how workable a job is from the target region; 0 means it is not and the job is rejected.
    "anywhere": 40.0, "region_remote": 40.0, "emea": 34.0, "region_onsite": 30.0, "asia": 28.0,
    "remote_unclear": 16.0, "europe_contract": 16.0, "nl_remote": 0.0, "nl_onsite": 0.0,
    "elsewhere_locked": 0.0, "elsewhere_onsite": 0.0,
}
DEFAULT_FX_TO_EUR = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17, "AED": 0.25, "CHF": 1.05, "SGD": 0.69, "AUD": 0.6, "CAD": 0.67,
                     "SEK": 0.087, "DKK": 0.134, "NOK": 0.086, "PLN": 0.23, "INR": 0.011, "CZK": 0.04, "HUF": 0.0025,
                     "RON": 0.2, "BRL": 0.17, "MXN": 0.05, "ZAR": 0.05, "PHP": 0.016, "NZD": 0.55, "HKD": 0.12,
                     "JPY": 0.0061, "SAR": 0.245, "QAR": 0.25, "TRY": 0.027}


class MissionMatching(BaseModel):
    """Scores every vacancy on the mission (work from the target region), see src/pipeline/mission.py. Off unless enabled."""
    enabled: bool = False
    route_weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_ROUTE_WEIGHTS))
    # Role family -> weight 0..1 (families in src/pipeline/mission.py); extra titles per family.
    role_families: dict[str, float] = Field(default_factory=dict)
    extra_titles: dict[str, list[str]] = Field(default_factory=dict)
    min_score: float = Field(default=60.0, ge=0, le=100)
    min_role_weight: float = Field(default=0.3, ge=0, le=1)
    training_points: float = Field(default=10.0, ge=0, le=10)
    salary_unknown_points: float = Field(default=5.0, ge=0, le=10)
    floor_eur_year: float = 30000.0  # neutral default; set your own in the search profile
    experience_penalty_years: int = Field(default=3, ge=1)
    fx_to_eur: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_FX_TO_EUR))
    # Employers to skip by name (e.g. a sector the candidate rules out), whole words.
    exclude_companies: list[str] = Field(default_factory=list)
    model_config = ConfigDict(extra="allow")


class JobSearchConfig(BaseModel):
    config_version: str
    updated_at: date
    source_of_truth: str = "career-os"
    roles: Roles
    hard_requirements: HardRequirements
    location: LocationConfig
    exclude_roles: list[str]
    # Whole-word title terms that remove a vacancy (e.g. sectors the candidate no longer targets).
    exclude_title_terms: list[str] = Field(default_factory=list)
    preferences: Preferences
    application: ApplicationConfig
    storage: StorageConfig = Field(default_factory=StorageConfig)
    integration_rules: IntegrationRules = Field(default_factory=IntegrationRules)
    career_strategy: CareerStrategy = Field(default_factory=CareerStrategy)
    career_tracks: CareerTracks | None = None
    career_level: CareerLevelConfig = Field(default_factory=CareerLevelConfig)
    netherlands_focus: NetherlandsFocus | None = None
    international: InternationalConfig | None = None
    target_region: TargetRegionConfig | None = None
    candidate_profile: CandidateProfile | None = None
    mission_matching: MissionMatching = Field(default_factory=MissionMatching)
    model_config = ConfigDict(extra="allow")

    @field_validator("config_version", mode="before")
    @classmethod
    def version_as_string(cls, value: Any) -> str:
        if value is None or str(value).strip() == "":
            raise ValueError("config_version is required")
        return str(value)

    @field_validator("source_of_truth")
    @classmethod
    def career_os_is_source(cls, value: str) -> str:
        # Notion was retired on 2026-11-16; older stored versions that still say "notion" are read as Career OS.
        if value.lower() not in {"career-os", "notion"}:
            raise ValueError("source_of_truth must be career-os")
        return "career-os"
