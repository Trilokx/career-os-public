from __future__ import annotations

import re

from src.config.models import JobSearchConfig

from . import region as tr
from .models import NormalizedJob


def _text(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def _contains_phrase(text: str, phrase: str) -> bool:
    phrase = _text(phrase)
    if not phrase:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


_DAY_WORDS = {"een": 1, "one": 1, "twee": 2, "two": 2, "drie": 3, "three": 3, "vier": 4, "four": 4}


def _home_share_office_days(text: str) -> int | None:
    """Office days implied by stated home-working days or percentage ("2 dagen thuis", "50% thuiswerken")."""
    match = re.search(r"\b([1-4]|een|twee|drie|vier|one|two|three|four)\s*(?:dag(?:en)?|days?)\s*(?:per\s*week\s*)?(?:thuis|vanuit huis|remote|from home)", text)
    if match:
        value = match.group(1)
        return 5 - (int(value) if value.isdigit() else _DAY_WORDS[value])
    match = re.search(r"\b(\d{2,3})\s*(?:procent\s*)?(?:thuis|vanuit huis|remote|from home|hybride)", text)
    if match and 0 < int(match.group(1)) <= 100:
        return max(0, round(5 * (1 - int(match.group(1)) / 100)))
    return None


def _office_days(text: str) -> int | None:
    home_based = _home_share_office_days(text)
    if home_based is not None:
        return home_based
    patterns = (
        r"\b([1-5])\s*(?:days?|dag(?:en)?)\s*(?:per|a|/|in|op)\s*(?:week|woche|week)?\b",
        r"\b(?:in|op)\s*(?:the\s*)?office\s*(?:for\s*)?([1-5])\s*(?:days?|dag(?:en)?)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "een": 1, "twee": 2, "drie": 3}
    for word, days in words.items():
        # Only office days; "twee dagen thuis" is handled above and must not read as two office days.
        if re.search(rf"\b{word}\s*(?:days?|dag(?:en)?)\s*(?:per\s*week\s*)?(?:in|op|on|at)\s*(?:the\s*|het\s*)?(?:office|kantoor|locatie)\b", text):
            return days
    return None


def classify_office_requirement(job: NormalizedJob) -> str:
    text = _text(f"{job.location_raw}\n{job.description[:12000]}")
    if re.search(r"\bfully[- ]onsite\b|\bonsite only\b|\b100%\s*(?:on[- ]?site|office)\b|\bvolledig\s+op\s+kantoor\b", text):
        return "fully_onsite"
    days = _office_days(text)
    if days is not None:
        # 3plus_days_week has meant four or more days since the separate 3_days_week category.
        if days >= 4:
            return "3plus_days_week"
        if days == 3:
            return "3_days_week"
        if days == 2:
            return "2_days_week"
        return "<=1_day_week"
    if re.search(r"\bhybrid\b|\bhybride\b|\bpartially remote\b|\bgedeeltelijk remote\b", text):
        return "unknown"
    if re.search(r"\boptional office\b|\boffice optional\b|\bkantoor optioneel\b|\boptioneel kantoor\b", text):
        return "optional_office"
    if job.remote_type in {"worldwide", "multi_country", "remote"}:
        return "fully_remote"
    if job.remote_type == "onsite" or re.search(r"\bon[- ]?site\b|\bonsite\b", _text(job.location_raw)):
        return "fully_onsite"
    return "unknown"


def _work_location_fit(job: NormalizedJob, office_requirement: str, employer_geo: str) -> str:
    evidence = _text(" ".join(job.remote_evidence + [job.location_raw, job.description[:4000], job.country or ""]))
    if office_requirement in {"3plus_days_week", "fully_onsite"}:
        return "incompatible"
    if office_requirement == "<=1_day_week":
        return "hybrid_0_1_day"
    if office_requirement == "2_days_week":
        return "hybrid_2_days"
    if office_requirement == "3_days_week":
        # Acceptability is a policy decision in filters; three days is not incompatible by itself.
        return "hybrid_3_days"
    if job.remote_type == "worldwide":
        return "remote_global_confirmed"
    if job.remote_type == "multi_country" and re.search(r"\b(?:eu|europe|european|emea)\b", evidence):
        return "remote_eu_confirmed"
    if re.search(r"\b(?:netherlands|nederland|nl|dutch)\b", evidence) and job.remote_type in {"remote", "multi_country", "worldwide"}:
        return "remote_from_nl_confirmed"
    if employer_geo == "target_region" and job.remote_type not in {"onsite"}:
        return "region_relocation_possible"
    if job.remote_type in {"remote", "multi_country", "worldwide"}:
        return "unclear"
    return "unclear"


def _employer_geo(job: NormalizedJob, config: JobSearchConfig) -> str:
    text = _text(" ".join([job.company, job.location_raw, job.country or "", job.description[:3000]]))
    if tr.in_region(None, text, config):
        return "target_region"
    if re.search(r"\b(?:netherlands|nederland|amsterdam|rotterdam|den haag|the hague|delft|utrecht|rijnmond)\b", text):
        return "netherlands"
    if re.search(r"\b(?:europe|european union|eu|emea|germany|belgium|france|spain|portugal|ireland|italy|poland)\b", text):
        return "europe"
    if tr.active(config):
        for industry in config.target_region.industries:
            if _contains_phrase(text, industry):
                return "international_other"
    return "international_other" if text.strip() else "unknown"


def _salary_signal(job: NormalizedJob, config: JobSearchConfig) -> str:
    floor = config.preferences.salary_hard_floor
    if floor is None or job.salary_min is None and job.salary_max is None:
        return "unknown"
    configured_currency = str(getattr(config.preferences, "salary_currency", "EUR")).upper()
    if job.salary_currency and configured_currency and str(job.salary_currency).upper() != configured_currency:
        # No provider conversion or compensation-period normalization is available in this phase.
        return "unknown"
    salary_context = _text(f"{job.description[:8000]} {job.location_raw} {job.raw_metadata}")
    if not re.search(r"per\s+year|/\s*year|per\s+annum|annual|annually|jaarlijks|per\s+jaar|bruto\s+per\s+jaar", salary_context):
        # Without explicit period evidence, a numeric ATS field may be hourly, monthly or daily.
        return "unknown"
    high = job.salary_max if job.salary_max is not None else job.salary_min
    low = job.salary_min if job.salary_min is not None else job.salary_max
    assert high is not None and low is not None
    if high < floor:
        return "below_floor"
    if low >= floor:
        return "above_floor" if high > floor else "meets_floor"
    return "meets_floor"


HOME_WORK_SIGNAL = re.compile(
    r"\bthuis\s*werk|\bthuiswerk|\bhybride\s+werk|\bplaats\s*(?:en\s*)?tijd\s*onafhankelijk|\bwerken\s+vanuit\s+huis"
    r"|\bhybrid\s+work|\bwork\s+from\s+home|\bremote\s+first\b"
)
CAR_SIGNAL = re.compile(r"\blease\s*auto|\bleaseauto|\bauto\s+van\s+de\s+zaak|\bcompany\s+car|\bmobiliteitsbudget")


def required_experience_years(text: str) -> int | None:
    """Strictest explicitly required years of experience in normalized text, taking the lower bound of ranges."""
    patterns = (
        r"\b(?:minimaal|minstens|ten minste|at least|minimum(?: of)?)\s*(\d{1,2})\s*(?:\d{1,2}\s*)?(?:jaar|years?)",
        r"\b(\d{1,2})\s*(?:tot\s*|to\s*)?(?:\d{1,2}\s*)?(?:jaar|years?)\s*(?:of\s*)?(?:relevante\s*|relevant\s*|professional\s*|aantoonbare\s*)?(?:werk)?(?:ervaring|experience)",
        # "4+ years in business development", "3 years as a customer success manager", "5 jaar als adviseur"
        r"\b(\d{1,2})\s*(?:tot\s*|to\s*)?(?:\d{1,2}\s*)?(?:jaar|years?)\s+(?:in|as|als|within|working)\s+(?:a\s+|an\s+|een\s+)?(?:\w+\s+){0,3}"
        r"(?:role|roles|rol|functie|development|success|sales|management|beheer|consulting|operations|account|position|industry|sector)",
    )
    found = [int(m) for p in patterns for m in re.findall(p, text)]
    found = [n for n in found if 0 < n <= 20]
    return max(found) if found else None


def _track_classification(job: NormalizedJob, config: JobSearchConfig) -> tuple[str, list[str]]:
    if not config.career_tracks:
        return "unknown", ["no career_tracks configured"]
    title = _text(job.title)
    body = _text(job.description[:20000])
    candidates: list[tuple[float, float, str, str]] = []
    for track_name, track in config.career_tracks.model_dump().items():
        if not isinstance(track, dict):
            continue
        title_hits = [term for term in track.get("titles", []) if _contains_phrase(title, term)]
        body_hits = [term for term in track.get("query_families", []) if _contains_phrase(body, term)]
        score = len(title_hits) * 3.0 + min(len(body_hits), 3) * 0.2
        if title_hits:
            candidates.append((score, float(track.get("weight", 0.0)), track_name, title_hits[0]))
    if not candidates:
        return "unknown", ["no configured track title matched"]
    candidates.sort(reverse=True)
    return candidates[0][2], [f"title matched configured track signal: {candidates[0][3]}"]


def _career_level(job: NormalizedJob, config: JobSearchConfig, track: str) -> tuple[str, list[str]]:
    title = _text(job.title)
    body = _text(f"{job.title}\n{job.description[:12000]}")
    if any(_contains_phrase(title, signal) for signal in config.career_level.too_senior_signals):
        return "too_senior", ["title matched too-senior signal"]
    if any(_contains_phrase(title, signal) for signal in config.career_level.below_target_signals):
        return "below_target", ["title matched below-target signal"]
    if any(_contains_phrase(body, signal) for signal in config.career_level.stretch_signals):
        return "stretch_hbo", ["responsibilities matched stretch signal"]
    if track != "unknown":
        return "target_hbo", ["configured target track matched"]
    return "unknown", ["career level requires content review"]


def _region_value(job: NormalizedJob, config: JobSearchConfig, track: str, geo: str) -> str:
    if not tr.active(config):
        return "none"
    text = _text(f"{job.company} {job.title} {job.description[:8000]}")
    industry_hit = any(_contains_phrase(text, industry) for industry in config.target_region.industries)
    if geo == "target_region" and (track != "unknown" or industry_hit):
        return "high"
    if geo == "target_region" or industry_hit and track != "unknown":
        return "medium"
    return "none"


def classify_job(job: NormalizedJob, config: JobSearchConfig) -> NormalizedJob:
    track, track_reasons = _track_classification(job, config)
    career_level, level_reasons = _career_level(job, config, track)
    office_requirement = classify_office_requirement(job)
    employer_geo = _employer_geo(job, config)
    work_location_fit = _work_location_fit(job, office_requirement, employer_geo)
    region_value = _region_value(job, config, track, employer_geo)
    salary_signal = _salary_signal(job, config)
    body = _text(f"{job.title}\n{job.description[:20000]}")
    required_years = required_experience_years(body)
    home_signal = bool(HOME_WORK_SIGNAL.search(body))

    level_score = {"target_hbo": 1.0, "stretch_hbo": 0.8, "unknown": 0.0, "below_target": -2.0, "too_senior": -2.0}[career_level]
    location_score = {
        "remote_from_nl_confirmed": 1.0,
        "remote_eu_confirmed": 0.95,
        "remote_global_confirmed": 1.0,
        "hybrid_0_1_day": 0.9,
        "hybrid_2_days": 0.45,
        "hybrid_3_days": 0.25,
        "region_relocation_possible": 0.55,
        "unclear": 0.2,
        "incompatible": -2.0,
    }[work_location_fit]
    salary_score = {"above_floor": 1.0, "meets_floor": 0.8, "unknown": 0.3, "below_floor": -2.0}[salary_signal]
    track_weight = 0.0
    if config.career_tracks and track != "unknown":
        track_weight = float(getattr(config.career_tracks, track).weight)
    region_score = {"high": 0.3, "medium": 0.15, "none": 0.0}[region_value]
    commute_score = 0.0
    if job.commute_minutes is not None:
        commute_score = 0.3 if job.commute_minutes <= 30 else 0.15 if job.commute_minutes <= 45 else 0.0
    experience_score = 0.0
    penalty_years = config.career_level.experience_penalty_years
    if required_years is not None and penalty_years and required_years >= penalty_years:
        experience_score = -0.4 if required_years < penalty_years + 2 else -0.8
    remote_confirmed = work_location_fit in {"remote_global_confirmed", "remote_eu_confirmed", "remote_from_nl_confirmed"}
    ranking = {
        "commute_fit": commute_score,
        "home_work_signal": 0.3 if home_signal and not remote_confirmed else 0.0,
        "company_car": 0.15 if CAR_SIGNAL.search(body) else 0.0,
        "experience_gap": experience_score,
        "career_progression": level_score,
        "track_weight": track_weight,
        "location_fit": location_score,
        "salary_fit": salary_score,
        "region_strategic_value": region_score,
    }
    return job.model_copy(update={
        "career_track": track,
        "career_level": career_level,
        "office_requirement": office_requirement,
        "work_location_fit": work_location_fit,
        "employer_geo": employer_geo,
        "region_strategic_value": region_value,
        "salary_signal": salary_signal,
        "classification_reasons": track_reasons + level_reasons
        + ([f"requires {required_years}+ years experience"] if required_years else [])
        + ([f"estimated commute {job.commute_minutes} min"] if job.commute_minutes is not None else []),
        "ranking_components": ranking,
    })
