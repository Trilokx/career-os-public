from __future__ import annotations

import re

from src.config.models import JobSearchConfig

from . import region as tr
from .career import _text, classify_job, required_experience_years
from .models import GOVERNMENT_SOURCE, OFFICE_DAYS, NormalizedJob

GENERIC_EQUIVALENTS = {
    "operations": ["ops", "operational", "business systems", "process"],
    "automation": ["workflow", "no-code", "low-code", "orchestration", "integrations"],
    "implementation": ["deployment", "solutions delivery", "onboarding", "rollout"],
    "enablement": ["adoption", "training", "transformation"],
    "tooling": ["systems", "platform operations", "business applications"],
    "customer success": ["customer experience", "client success", "solutions consultant"],
    "trading technology": ["capital markets", "financial markets", "trading platform"],
}


def _phrases(config: JobSearchConfig) -> list[str]:
    seeds = config.roles.primary + config.roles.secondary + config.roles.domains
    if config.career_tracks:
        for track in config.career_tracks.model_dump().values():
            if isinstance(track, dict):
                seeds.extend(track.get("titles", []))
                seeds.extend(track.get("query_families", []))
    if tr.active(config):
        seeds.extend(config.target_region.search_queries)
    phrases = {x.lower() for x in seeds}
    for key, values in GENERIC_EQUIVALENTS.items():
        if any(key in seed.lower() or seed.lower() in key for seed in seeds):
            phrases.update(values)
    return sorted(phrases)


def _contains(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def relevance_score(job: NormalizedJob, config: JobSearchConfig) -> float:
    title, body = job.title.lower(), job.description.lower()[:20000]
    title_score = 0.0
    body_score = 0.0
    for phrase in _phrases(config):
        if _contains(title, phrase):
            title_score += 3.0
        elif _contains(body, phrase):
            body_score += 0.15
        tokens = [t for t in re.findall(r"[a-z0-9]+", phrase) if len(t) > 1]
        if tokens and all(_contains(title, t) for t in tokens):
            title_score += 1.5
    # Description evidence can rank a relevant title, but cannot make an unrelated title relevant.
    return round(title_score + min(body_score, 1.0), 2)


def _v2_location_reject(job: NormalizedJob, config: JobSearchConfig) -> str | None:
    limit = config.location.reject_office_days_per_week_gte
    if job.source == GOVERNMENT_SOURCE and config.location.public_sector_reject_office_days_per_week_gte:
        limit = config.location.public_sector_reject_office_days_per_week_gte
    if OFFICE_DAYS.get(job.office_requirement, 0) >= limit:
        return f"office_requirement={job.office_requirement}"
    if job.work_location_fit == "incompatible":
        return "work location is incompatible with remote/hybrid policy"
    if config.preferences.salary_hard_floor is not None and job.salary_signal == "below_floor":
        return "published salary is below configured floor"
    return None


REMOTE_FITS = {"remote_global_confirmed", "remote_eu_confirmed", "remote_from_nl_confirmed"}
LANGUAGE_NAMES = {
    "dutch": ["dutch", "nederlands"], "english": ["english", "engels"], "german": ["german", "deutsch", "duits"],
    "french": ["french", "francais", "frans"], "italian": ["italian", "italiano", "italiaans"],
    "spanish": ["spanish", "espanol", "spaans"], "portuguese": ["portuguese", "portugues"],
    "mandarin": ["mandarin", "chinese"], "japanese": ["japanese"], "korean": ["korean"], "arabic": ["arabic", "arabisch"],
    "polish": ["polish", "pools"], "turkish": ["turkish", "turks"], "swedish": ["swedish"], "danish": ["danish"],
    "norwegian": ["norwegian"], "finnish": ["finnish"], "russian": ["russian", "russisch"], "ukrainian": ["ukrainian"],
    "romanian": ["romanian"], "hungarian": ["hungarian"], "czech": ["czech"], "slovak": ["slovak"], "greek": ["greek"],
    "bulgarian": ["bulgarian"], "croatian": ["croatian"], "serbian": ["serbian"], "hebrew": ["hebrew"], "hindi": ["hindi"],
    "urdu": ["urdu"], "bengali": ["bengali", "bangla"], "tamil": ["tamil"], "sinhala": ["sinhala", "sinhalese"],
    "vietnamese": ["vietnamese"], "thai": ["thai"], "indonesian": ["indonesian", "bahasa"], "malay": ["malay"],
    "tagalog": ["tagalog", "filipino"], "persian": ["persian", "farsi"], "cantonese": ["cantonese"], "swahili": ["swahili"],
}
PLUS = re.compile(r"\b(?:plus|advantage|bonus|preferred|nice to have|nice-to-have|pre|pré|pluspunt|is welkom|beneficial|desirable)\b")
GERMAN_WORDS = re.compile(r"\b(?:und|wir|sie|fur|mit|bei|deine|unser|unsere|ihre)\b")


def _required_foreign_language(job: NormalizedJob, config: JobSearchConfig) -> str | None:
    accepted = {lang.lower() for lang in config.preferences.accepted_languages}
    if not accepted:
        return None
    text = _text(f"{job.title}\n{job.description[:12000]}")
    for language, names in LANGUAGE_NAMES.items():
        if language in accepted:
            continue
        name = "(?:" + "|".join(names) + ")"
        pattern = (rf"\b{name} (?:speaking|speaker)\b|\b(?:fluent|fluency|native|business level|proficient|proficiency|excellent|strong|vloeiend)(?: \w+){{0,5}} {name}\b"
                   rf"|\b{name}(?: \w+){{0,3}} (?:required|is a must|mandatory|vereist|essential)\b")
        for match in re.finditer(pattern, text):
            # "Spanish is a plus" is a wish, not a requirement.
            if not PLUS.search(text[match.end():match.end() + 50]):
                return language
    if "german" not in accepted and len(GERMAN_WORDS.findall(text)) >= 12:
        return "german"
    return None


def _commute_reject(job: NormalizedJob, config: JobSearchConfig) -> str | None:
    loc = config.location
    if job.commute_minutes is None or not loc.commute_max_minutes or job.work_location_fit in REMOTE_FITS:
        return None
    limit = loc.commute_max_minutes
    if loc.commute_max_minutes_low_office and job.office_requirement in {"<=1_day_week", "optional_office"}:
        limit = loc.commute_max_minutes_low_office
    if job.commute_minutes > limit:
        return f"estimated commute {job.commute_minutes} min exceeds {limit} min"
    return None


COUNTRY_ALIASES = {"nl": ["nl", "nld", "netherlands", "the netherlands", "nederland", "holland"]}

# A region or place outside Europe in the title or location, e.g. "Customer Success Manager - AMER" or
# "CSM, Canada (Toronto)", while the ATS still says "Anywhere in the World". Europe in the same text keeps the job.
_US_STATES = ("alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|"
              "indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|"
              "montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|"
              "oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|"
              "washington|west virginia|wisconsin|wyoming")
_PLACES = ("toronto|vancouver|montreal|calgary|ottawa|nyc|san francisco|bay area|los angeles|chicago|austin|seattle|boston|"
           "denver|atlanta|dallas|miami|sao paulo|são paulo|buenos aires|mexico city|bogota|bangalore|bengaluru|mumbai|"
           "delhi|hyderabad|singapore|sydney|melbourne|brisbane|perth|auckland|tokyo|manila|lahore|islamabad|karachi|"
           "london|manchester|johannesburg|cape town|zar")
# The UK counts as outside: since Brexit a UK-only role needs a work visa.
REGION_LOCK = re.compile(
    r"\b(?:amer|americas|north america|south america|latam|apac|anz|us|usa|u\.s\.?|united states|canada|canadian|mexico|"
    r"brazil|india|australia|new zealand|philippines|pakistan|south africa|uk|united kingdom|vic|nsw|qld|"
    r"saudi arabia|ksa|riyadh|jeddah|qatar|doha|kuwait|bahrain|oman|muscat|"
    rf"{_US_STATES}|{_PLACES})\b", re.I)
EUROPE_OK = re.compile(r"\b(?:emea|europe|european|eu|netherlands|nederland|nl|benelux|worldwide|global)\b", re.I)


def _region_locked(job: NormalizedJob) -> str | None:
    location = "" if re.search(r"anywhere|remote", job.location_raw or "", re.I) and not REGION_LOCK.search(job.location_raw or "") else job.location_raw
    text = f"{job.title} | {location}"
    hit = REGION_LOCK.search(text)
    if not hit or EUROPE_OK.search(text):
        return None
    return f"region lock outside Europe: {hit.group(0)}"


def _onsite_location_allowed(job: NormalizedJob, config: JobSearchConfig) -> bool:
    countries = [c.lower() for c in config.location.onsite_countries]
    if not countries or job.remote_type not in {"unknown", "onsite", "hybrid"} or job.source == GOVERNMENT_SOURCE:
        return True
    names = {alias for c in countries for alias in COUNTRY_ALIASES.get(c, [c])}
    if str(job.country or "").lower() in names:
        return True
    places = names | {r.lower() for r in config.netherlands_focus.primary_regions + config.netherlands_focus.secondary_regions}
    location = job.location_raw.lower()
    return any(_contains(location, place) for place in places)


# Where the candidate wants to work, chosen in the search profile (config.work_areas). Each job falls in one area;
# it stays when the profile includes an area that can take it (a worldwide-remote job also suits someone in the NL).
WORK_AREAS = ("nl", "remote_nl", "remote_eu", "remote_anywhere", "region_onsite", "region_remote")
ACCEPTED_BY = {
    "nl": {"nl"},
    "remote_nl": {"remote_nl", "remote_eu"},
    "remote_eu": {"remote_eu", "remote_nl"},
    "remote_anywhere": {"remote_anywhere", "remote_eu", "remote_nl"},
    "region_onsite": {"region_onsite"},
    "region_remote": {"region_remote", "region_onsite", "remote_anywhere"},
}


def work_areas(config: JobSearchConfig) -> set[str]:
    configured = [a for a in (getattr(config, "work_areas", None) or []) if a in WORK_AREAS]
    if configured:
        return set(configured)
    areas = {"nl", "remote_nl", "remote_eu", "remote_anywhere"}
    if tr.active(config):
        areas |= {"region_onsite", "region_remote"}
    return areas


def in_target_region(job: NormalizedJob, config: JobSearchConfig | None) -> bool:
    return tr.in_region(job.country, job.location_raw, config)


def job_area(job: NormalizedJob, config: JobSearchConfig | None = None) -> str:
    remote = (job.remote_type in {"remote", "worldwide", "multi_country", "region_locked", "country_locked"}
              or str(job.work_location_fit or "").startswith("remote_"))
    if in_target_region(job, config):
        return "region_remote" if remote else "region_onsite"
    if job.work_location_fit == "remote_global_confirmed" or job.remote_type == "worldwide":
        return "remote_anywhere"
    if job.work_location_fit == "remote_eu_confirmed" or job.remote_type == "multi_country":
        return "remote_eu"
    return "remote_nl" if remote else "nl"


def _reject(job: NormalizedJob, reason: str, result: str = "structural_reject") -> NormalizedJob:
    job.filter_result, job.filter_reason, job.pipeline_outcome = result, reason, "deterministic_reject"
    return job


def _excluded_role(job: NormalizedJob, config: JobSearchConfig) -> str | None:
    excluded = set(config.exclude_roles)
    text = f"{job.title} {job.description[:5000]}".lower()
    if "commission_only_sales" in excluded and re.search(r"commission[- ]only|100% commission", text):
        return "commission-only sales"
    if "generic_call_center" in excluded and re.search(r"call cent(?:er|re)|telemarketing|livechat|customer service (?:representative|specialist|agent)", text):
        return "generic call center"
    if "heavy_professional_software_engineering" in excluded and re.search(
        r"\b(?:software|backend|frontend|full.?stack|machine learning|ml|devops|data) (?:developer|engineer)\b|\b(?:java|python|react|golang|blockchain) developer\b|\btech lead\b", job.title.lower()
    ):
        return "heavy/senior software engineering"
    return None


def apply_mission(job: NormalizedJob, config: JobSearchConfig) -> NormalizedJob:
    """Mission mode: cheap hard rules first, then the explainable 0-100 mission score decides (see mission.py)."""
    from .mission import assess, route_label

    settings = config.mission_matching
    if tr.nationals_only(job.title, config):
        return _reject(job, "reserved for nationals")
    company = _text(job.company or "")
    if (hit := next((c for c in settings.exclude_companies if _contains(company, _text(c))), None)):
        return _reject(job, f"excluded company: {hit}")
    if (hit := next((t for t in config.exclude_title_terms if _contains(_text(job.title), _text(t))), None)):
        return _reject(job, f"excluded title term: {hit}")
    if config.career_level.reject_too_senior and job.career_level == "too_senior":
        return _reject(job, "too-senior career level")
    if (language := _required_foreign_language(job, config)):
        return _reject(job, f"requires {language}")
    years = required_experience_years(_text(f"{job.title}\n{job.description[:20000]}"))
    if config.career_level.experience_reject_years and years is not None and years >= config.career_level.experience_reject_years:
        return _reject(job, f"requires {years}+ years experience")
    if (role := _excluded_role(job, config)):
        return _reject(job, role)

    fit = assess(job, config, years)
    job.mission_route, job.mission_family, job.training = fit.route, fit.family, fit.training
    job.mission_reasons, job.mission_gaps = fit.reasons, fit.gaps
    if fit.reject:
        return _reject(job, fit.reject)
    role_weight = float(settings.role_families.get(fit.family or "", 0.0))
    if fit.family and role_weight < settings.min_role_weight:
        # A title in a family the profile ranks low (e.g. quota sales) is not rescued by older profile titles.
        job.mission_score, job.ranking_components = fit.score, dict(fit.parts)
        return _reject(job, f"role family {fit.family} ranked low in the profile", "relevance_reject")
    if role_weight < settings.min_role_weight:
        # A title from the profile's own roles still counts, with half the role points.
        if relevance_score(job.model_copy(update={"description": ""}), config) >= 1.5:
            fit.parts["role"] = 12.5
            fit.score = round(min(100.0, sum(fit.parts.values())), 1)
            job.mission_reasons = [r for r in fit.reasons if not r.startswith("Rol:")] + ["Rol: past bij je zoekprofiel"]
            job.mission_gaps = [g for g in fit.gaps if "buiten je doelrollen" not in g]
        else:
            job.mission_score, job.ranking_components = fit.score, dict(fit.parts)
            return _reject(job, "role outside the target families", "relevance_reject")
    job.mission_score = fit.score
    job.ranking_components = dict(fit.parts)
    job.relevance_score = relevance_score(job, config)
    job.priority_score = fit.score
    if fit.score < settings.min_score:
        return _reject(job, f"mission score {fit.score:.0f} below {settings.min_score:.0f} ({route_label(fit.route, tr.label(config))})", "relevance_reject")
    job.filter_result, job.filter_reason, job.pipeline_outcome = "candidate", None, "deterministic_candidate"
    return job


def apply_filters(job: NormalizedJob, config: JobSearchConfig) -> NormalizedJob:
    job = classify_job(job, config)
    if config.mission_matching.enabled:
        return apply_mission(job, config)
    hard = config.hard_requirements
    v2_policy = config.location.enforce_hybrid_policy

    area = job_area(job, config)
    if not work_areas(config) & ACCEPTED_BY[area]:
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", f"work area {area} not in search profile", "deterministic_reject"
        return job
    if tr.nationals_only(job.title, config):
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "reserved for nationals", "deterministic_reject"
        return job
    # A job in the target region is judged as a regional job: office days, commute and the Dutch on-site rule do not apply to it.
    if area.startswith("region"):
        v2_policy = False
        hard = hard.model_copy(update={"fully_remote": False})

    if v2_policy:
        location_reason = _v2_location_reject(job, config)
        if not location_reason and not _onsite_location_allowed(job, config):
            location_reason = "no remote evidence and job location is outside the configured on-site countries"
        location_reason = location_reason or _commute_reject(job, config)
        if location_reason:
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", location_reason, "deterministic_reject"
            return job
        if config.career_level.reject_below_target and job.career_level == "below_target":
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "below-target career level", "deterministic_reject"
            return job
        if config.career_level.reject_too_senior and job.career_level == "too_senior":
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "too-senior career level", "deterministic_reject"
            return job
    else:
        if hard.fully_remote and job.remote_type in {"onsite", "hybrid"}:
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", f"remote_type={job.remote_type}", "deterministic_reject"
            return job
        if hard.fully_remote and job.remote_type == "unknown":
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "no reliable remote evidence", "deterministic_reject"
            return job

    if job.source != GOVERNMENT_SOURCE and not area.startswith("region") and (region := _region_locked(job)):
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", region, "deterministic_reject"
        return job
    if hard.reject_us_only and job.remote_type == "country_locked" and any(
        x in " ".join(job.remote_evidence).lower() for x in ["us-only", "united states"]
    ):
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "US-only", "deterministic_reject"
        return job
    if hard.netherlands_or_eu_applicant_eligible and job.remote_type == "country_locked" and not area.startswith("region"):
        evidence = f"{job.location_raw} {' '.join(job.remote_evidence)}".lower()
        if not re.search(r"\b(?:eu|europe|european|netherlands|nederland)\b", evidence):
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "country-locked without NL/EU eligibility evidence", "deterministic_reject"
            return job
    if hard.netherlands_or_eu_applicant_eligible and job.remote_type == "region_locked" and not area.startswith("region"):
        evidence = f"{job.location_raw} {' '.join(job.remote_evidence)} {job.title}".lower()
        if re.search(r"\b(?:americas|latam|apac|south america|north america|us|usa|canada)\b", evidence):
            job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "region lock excludes NL/EU applicant", "deterministic_reject"
            return job
    language = _required_foreign_language(job, config)
    if language:
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", f"requires {language}", "deterministic_reject"
        return job
    reject_years = config.career_level.experience_reject_years
    years = required_experience_years(_text(f"{job.title}\n{job.description[:20000]}"))
    if reject_years and years is not None and years >= reject_years:
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", f"requires {years}+ years experience", "deterministic_reject"
        return job
    # Official-page verification is a ChatGPT-owned final gate. Discovery deliberately keeps
    # otherwise eligible leads even when a source has not yielded an official URL yet.
    excluded_term = next((t for t in config.exclude_title_terms if _contains(_text(job.title), _text(t))), None)
    if excluded_term:
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", f"excluded title term: {excluded_term}", "deterministic_reject"
        return job
    excluded = set(config.exclude_roles)
    text = f"{job.title} {job.description[:5000]}".lower()
    if "commission_only_sales" in excluded and re.search(r"commission[- ]only|100% commission", text):
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "commission-only sales", "deterministic_reject"
        return job
    if "generic_call_center" in excluded and re.search(r"call cent(?:er|re)|telemarketing|livechat|customer service (?:representative|specialist|agent)", text):
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "generic call center", "deterministic_reject"
        return job
    if "heavy_professional_software_engineering" in excluded and re.search(
        r"\b(?:software|backend|frontend|full.?stack|machine learning|ml|devops|data) (?:developer|engineer)\b|\b(?:java|python|react|golang|blockchain) developer\b|\btech lead\b", job.title.lower()
    ):
        job.filter_result, job.filter_reason, job.pipeline_outcome = "structural_reject", "heavy/senior software engineering", "deterministic_reject"
        return job
    job.relevance_score = relevance_score(job, config)
    components = dict(job.ranking_components)
    components["relevance"] = round(min(job.relevance_score / 3.0, 3.0), 4)
    job.ranking_components = components
    job.priority_score = round(sum(components.values()), 4)
    title_probe = job.model_copy(update={"description": ""})
    if relevance_score(title_probe, config) < 1.5:
        job.filter_result, job.filter_reason, job.pipeline_outcome = "relevance_reject", "insufficient role/domain relevance", "deterministic_reject"
    else:
        job.filter_result, job.filter_reason, job.pipeline_outcome = "candidate", None, "deterministic_candidate"
    return job
