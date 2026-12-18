"""Mission fit: can this job be done from the target region, does the role fit, and is it worth it?

Every vacancy gets a score from 0 to 100 built from five explainable parts, plus the reasons and gaps in plain
Dutch so the board can say *why* a job is there:

| Part     | Max | Question                                                                                  |
|----------|-----|-------------------------------------------------------------------------------------------|
| route    | 40  | Can the work be done while living in the target region (worldwide, a region, a local employer)? |
| role     | 25  | Does the title belong to a role family the profile targets, and how much?                 |
| level    | 15  | Junior-to-medior, no senior title, no long specialist experience demanded                 |
| salary   | 10  | At or above the floor (EUR per year / day / hour, or local currency per month for the region)  |
| training | 10  | A traineeship, academy, paid certification or explicit training on the job                |

The role families below are a general job taxonomy, not personal criteria: the search profile decides which
families count and how much (`mission_matching.role_families`), and can add its own titles.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.config.models import JobSearchConfig, MissionMatching

from . import region as tr
from .models import NormalizedJob

def route_label(route_name: str, region_name: str = "de doelregio") -> str:
    """Plain-Dutch label of a route; the target region's name comes from the search profile."""
    return {
        "anywhere": f"wereldwijd remote: werkbaar vanuit {region_name}",
        "region_remote": f"remote bij een werkgever in {region_name}",
        "emea": f"remote in een bredere regio (EMEA/Midden-Oosten): werkbaar vanuit {region_name} (vaak als contractor of via EOR)",
        "asia": f"remote in Azië/APAC: werkbaar vanuit {region_name} of Azië",
        "region_onsite": f"op locatie in {region_name}",
        "remote_unclear": "remote, maar niet vermeld vanuit welke landen",
        "europe_contract": f"remote binnen Europa: vanuit {region_name} alleen als contractor of met toestemming",
        "nl_remote": "remote vanuit Nederland",
        "nl_onsite": "op locatie of hybride in Nederland",
        "elsewhere_locked": "remote, maar alleen voor inwoners van een ander land",
        "elsewhere_onsite": f"op locatie buiten Nederland en {region_name}",
    }[route_name]


# General role taxonomy: family -> title phrases (lower case, whole words).
ROLE_FAMILIES: dict[str, tuple[str, ...]] = {
    "implementation_onboarding": (
        "implementation specialist", "implementation consultant", "implementation manager", "implementation analyst",
        "implementation coordinator", "onboarding specialist", "onboarding manager", "onboarding consultant",
        "customer onboarding", "client onboarding", "technical onboarding", "deployment specialist", "solutions consultant",
        "implementatieconsultant", "implementatie consultant", "applicatieconsultant",
    ),
    "functional_application": (
        "functional analyst", "functional consultant", "application specialist", "application support",
        "application analyst", "applications analyst", "product specialist", "product support specialist",
        "technical support specialist", "support specialist", "support analyst", "customer support specialist",
        "functioneel beheerder", "applicatiebeheerder", "functioneel applicatiebeheerder", "systems analyst",
    ),
    "immigration_mobility": (
        "immigration specialist", "immigration coordinator", "immigration consultant", "immigration case manager",
        "immigration analyst", "immigration associate", "immigration officer", "visa specialist", "visa coordinator",
        "visa officer", "visa consultant", "global mobility", "mobility specialist", "mobility coordinator",
        "relocation specialist", "relocation coordinator", "relocation consultant", "documentation specialist",
        "immigration case", "visa case", "compliance associate", "kyc analyst", "kyc specialist", "onboarding compliance",
    ),
    "government_services": (
        "government relations officer", "government relations", "government liaison", "government services",
        "public relations officer", "pro officer", "pro coordinator", "business setup consultant", "company formation",
        "specialist burgerzaken", "adviseur burgerzaken", "brp", "informatieadviseur", "adviseur dienstverlening",
    ),
    "business_process": (
        "business analyst", "process analyst", "operations analyst", "business process", "process specialist",
        "procesadviseur", "procescoordinator", "procescoördinator", "data quality", "quality analyst",
    ),
    "recruitment": (
        "recruiter", "talent acquisition", "recruitment consultant", "recruitment coordinator", "sourcer",
        "talent sourcer", "recruitment specialist", "people operations", "hr coordinator", "hr specialist",
    ),
    "customer_success": (
        "customer success", "client success", "account manager", "customer experience specialist",
        "client services", "client service", "customer operations", "accountmanager",
    ),
    "operations": (
        "operations coordinator", "operations specialist", "operations associate", "operations executive",
        "business operations", "project coordinator", "projectcoordinator", "program coordinator", "office manager",
        "operations manager",
    ),
    "sales_quota": (
        "business development", "sales development", "sales executive", "account executive", "inside sales",
        "sales representative", "sales manager", "enterprise account", "territory account", "sales account",
        "strategic account", "key account", "renewals", "partner sales", "channel sales", "growth consultant",
    ),
}

FAMILY_LABEL = {
    "implementation_onboarding": "implementatie/onboarding", "functional_application": "functioneel/applicatiebeheer en support",
    "immigration_mobility": "immigratie, visa en global mobility", "government_services": "overheidsdiensten/PRO",
    "business_process": "business-/procesanalyse", "recruitment": "recruitment", "customer_success": "customer success",
    "operations": "operations", "sales_quota": "sales met target",
}

TRAINING = re.compile(
    r"\b(?:traineeship|trainee|graduate (?:programme|program|scheme)|academy|bootcamp|apprenticeship|leerwerk\w*|"
    r"opleidingstraject|we (?:will )?train you|training (?:is )?provided|full training|paid training|on[- ]the[- ]job training|"
    r"(?:paid|sponsored|funded) certifications?|certification (?:is )?(?:paid|covered|sponsored)|learning (?:and development )?budget|"
    r"no (?:prior )?experience (?:is )?(?:required|needed)|entry[- ]level)\b", re.I)
TIMEZONE_GULF = re.compile(r"\b(?:gmt|utc)\s*\+\s*0?4\b|\bgulf standard time\b|\bgst\b", re.I)
MIDDLE_EAST = re.compile(r"\b(?:mena|middle east|gcc|gulf region|meta region|emea|europe,? middle east)\b", re.I)
ASIA = re.compile(r"\b(?:apac|asia|asia[- ]pacific|south[- ]?east asia|sea region)\b", re.I)
EUROPE = re.compile(r"\b(?:europe|european union|eu|eea|cet|cest)\b", re.I)
AMERICAS = re.compile(r"\b(?:americas|amer|north america|latam|south america|us|usa|u\.s\.?|united states|canada|est|pst|cst)\b", re.I)
ANYWHERE = re.compile(r"\b(?:work from anywhere|anywhere in the world|location[- ]independent|fully distributed|"
                      r"globally distributed|remote[- ]first,? (?:anywhere|global)|worldwide|global remote|remote \(global\))\b", re.I)
STRONG_ANYWHERE = re.compile(r"\b(?:work from anywhere|anywhere in the world|location[- ]independent|fully distributed team|"
                             r"hire (?:talent )?(?:from )?anywhere|remote from any country|regardless of (?:your )?location)\b", re.I)
US_SIGNALS = re.compile(r"\b(?:401\s?\(?k\)?|must be (?:based|located|authorized to work) in the (?:us|u\.s\.|united states)|"
                        r"us (?:citizens?|residents?) only|w-?2\b|eligible to work in the (?:us|united states)|"
                        r"u\.?s\.? citizenship|security clearance|fedramp)", re.I)
# A title or location naming one country or a non-European/Asian region: the job is for residents there.
TITLE_LOCK = re.compile(
    r"\b(?:us|usa|u\.s\.?|united states|canada|canadian|mexico|brazil|latam|americas|amer|north america|"
    r"uk|united kingdom|london|ireland|germany|dach|france|spain|italy|poland|nordics|australia|anz|new zealand|"
    r"india|philippines|pakistan|south africa|nigeria|kenya|singapore|japan|korea|china|hong kong|"
    r"saudi arabia|ksa|riyadh|qatar|kuwait|bahrain|oman|federal|sled|public sector us)\b|\[us\]|\b1099\b", re.I)
US_HOURS = re.compile(r"\b(?:est|edt|pst|pdt|cst|cdt|eastern time|pacific time|central time|us hours|us business hours|"
                      r"north american (?:hours|time zones?))\b", re.I)
# Generic seniority taxonomy: these titles are beyond a junior-to-medior next step.
SENIOR_TITLE = re.compile(r"\b(?:sr|snr|senior|lead|principal|head|director|vp|vice president|chief|staff|"
                          r"manager ii+|iii|iv|managers)\b", re.I)
SENIOR_ACCOUNTS = re.compile(r"\b(?:enterprise|strategic|global accounts?)\b", re.I)
# Roles that pay well below the floor almost everywhere, whatever the posting says.
LOW_PAID = re.compile(r"\b(?:virtual assistant|data entry|appointment setter|cold caller|chat support agent|"
                      r"customer service representative)\b", re.I)
NL = re.compile(r"\b(?:netherlands|nederland|holland|amsterdam|rotterdam|den haag|the hague|utrecht|eindhoven|delft)\b", re.I)


@dataclass
class MissionFit:
    score: float
    route: str
    family: str | None
    training: bool
    reject: str | None = None
    reasons: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    parts: dict[str, float] = field(default_factory=dict)


def _sentence(text: str) -> str:
    """Capital first letter only: str.capitalize() would turn "EMEA" into "emea"."""
    return text[:1].upper() + text[1:]


def _phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def _local_pay(currency: str | None) -> re.Pattern[str] | None:
    if not currency:
        return None
    return re.compile(rf"\b{re.escape(currency)}\s*([0-9]{{1,3}}(?:[,.\s][0-9]{{3}})+|[0-9]+(?:\.[0-9]+)?\s*k)\b", re.I)


def route(job: NormalizedJob, config: JobSearchConfig | None = None) -> str:
    loc = (job.location_raw or "").lower()
    desc = (job.description or "")[:6000]
    remote = job.remote_type in {"remote", "worldwide", "multi_country", "region_locked", "country_locked"} or \
        str(job.work_location_fit or "").startswith("remote_")
    if tr.in_region(job.country, job.location_raw, config):
        return "region_remote" if remote else "region_onsite"
    if not remote:
        in_nl = str(job.country or "").upper() in {"NL", "NLD"} or bool(NL.search(loc))
        return "nl_onsite" if in_nl else "elsewhere_onsite"
    region_text = f"{loc}\n{' '.join(job.remote_evidence)}\n{desc[:600]}"
    if job.remote_type == "country_locked":
        if str(job.country or "").upper() in {"NL", "NLD"} or NL.search(loc):
            return "nl_remote"
        return "elsewhere_locked"
    if US_SIGNALS.search(desc):
        return "elsewhere_locked"
    title = job.title or ""
    if TITLE_LOCK.search(title) and not (MIDDLE_EAST.search(title) or ASIA.search(title) or EUROPE.search(title)):
        return "elsewhere_locked"
    if TITLE_LOCK.search(loc) and not (MIDDLE_EAST.search(loc) or ASIA.search(loc) or EUROPE.search(loc)
                                       or re.search(r"\b(?:worldwide|anywhere|global)\b", loc)):
        return "elsewhere_locked"
    # "Worldwide" in a location means the job; in a description it often means the customers.
    if job.remote_type == "worldwide" and re.search(r"\b(?:worldwide|anywhere|global)\b", loc):
        return "anywhere"
    if ANYWHERE.search(loc) or STRONG_ANYWHERE.search(desc):
        return "anywhere"
    if TIMEZONE_GULF.search(desc) or MIDDLE_EAST.search(region_text):
        return "emea"
    if ASIA.search(region_text):
        return "asia"
    if AMERICAS.search(loc):
        return "elsewhere_locked"
    if EUROPE.search(region_text) or job.remote_type == "multi_country":
        return "europe_contract"
    return "remote_unclear"


def family(job: NormalizedJob, settings: MissionMatching) -> tuple[str | None, float]:
    """The best-weighted role family whose phrase appears in the title, and its weight (0..1)."""
    title = " ".join(re.findall(r"[a-z0-9äëïöüé]+", (job.title or "").lower()))
    matched = {name: float(settings.role_families.get(name, 0.0)) for name, phrases in ROLE_FAMILIES.items()
               if any(_phrase(title, p) for p in list(phrases) + [p.lower() for p in settings.extra_titles.get(name, [])])}
    if not matched:
        return None, 0.0
    # A sales title stays a sales title ("Sales Account Manager" is quota work, not customer success).
    if "sales_quota" in matched:
        return "sales_quota", matched["sales_quota"]
    name = max(matched, key=lambda n: matched[n])
    return name, matched[name]


def _per_year_eur(amount: float, currency: str, settings: MissionMatching, local: str | None = None) -> tuple[float, str] | None:
    rate = settings.fx_to_eur.get(currency.upper())
    if rate is None or amount <= 0:
        return None
    if local and currency.upper() == local.upper():
        # A region currency is quoted per month unless the figure is clearly a yearly one.
        period = "month" if amount < 100_000 else "year"
    elif amount >= 15_000:
        period = "year"
    elif amount >= 1_500:
        period = "month"
    elif amount >= 150:
        period = "day"
    else:
        period = "hour"
    factor = {"year": 1, "month": 12, "day": 220, "hour": 1760}[period]
    return amount * factor * rate, period


def salary(job: NormalizedJob, route_name: str, config: JobSearchConfig) -> tuple[float, str | None, str | None, str | None]:
    """(points, reason, gap, reject) for the published pay; unknown pay is neutral, clearly low pay rejects."""
    settings = config.mission_matching
    local = tr.configured(config)
    local_currency = (local.currency or "").upper() if local else ""
    amount = job.salary_max if job.salary_max is not None else job.salary_min
    currency = (job.salary_currency or "").upper()
    if amount is None and local_currency:
        pattern = _local_pay(local_currency)
        match = pattern.search(job.description or "")
        if match:
            raw = match.group(1).lower().replace(" ", "")
            amount = float(raw[:-1].replace(",", "")) * 1000 if raw.endswith("k") else float(re.sub(r"[,.]", "", raw))
            currency = local_currency
    if amount is None or not currency:
        return settings.salary_unknown_points, None, "salaris niet vermeld", None
    if route_name.startswith("region") and local_currency and currency == local_currency and amount < 100_000 and local.salary_floor_month:
        floor = local.salary_floor_month
        unit = f"{local_currency} {{:,.0f}}"
        if amount >= floor:
            return 10.0, f"salaris {unit.format(amount)}/maand ≥ vloer {unit.format(floor)}", None, None
        if amount >= 0.8 * floor:
            return 4.0, None, f"salaris {unit.format(amount)}/maand onder je vloer van {unit.format(floor)}", None
        return 0.0, None, None, f"salaris {unit.format(amount)}/maand te laag (vloer {unit.format(floor)})"
    converted = _per_year_eur(amount, currency, settings, local_currency or None)
    if converted is None:
        return settings.salary_unknown_points, None, f"salaris in {currency} niet om te rekenen", None
    per_year, period = converted
    floor = settings.floor_eur_year
    label = f"≈ €{per_year / 1000:,.0f}k per jaar ({currency} per {dict(year='jaar', month='maand', day='dag', hour='uur')[period]})"
    if per_year >= floor:
        return 10.0, f"salaris {label} ≥ vloer", None, None
    if per_year >= 0.85 * floor:
        return 5.0, None, f"salaris {label} net onder je vloer van €{floor / 1000:,.0f}k", None
    return 0.0, None, None, f"salaris {label} te laag"


def assess(job: NormalizedJob, config: JobSearchConfig, required_years: int | None) -> MissionFit:
    settings = config.mission_matching
    route_name = route(job, config)
    region_name = tr.label(config)
    route_points = float(settings.route_weights.get(route_name, 0.0))
    fit = MissionFit(score=0.0, route=route_name, family=None, training=False)
    if route_points <= 0:
        fit.reject = f"niet werkbaar vanuit {region_name}: {route_label(route_name, region_name)}"
        return fit
    if SENIOR_TITLE.search(job.title or ""):
        fit.reject = "te senior voor een volgende stap (senior/lead/head in de titel)"
        return fit
    if LOW_PAID.search(job.title or ""):
        fit.reject = "rol betaalt vrijwel altijd ver onder je vloer"
        return fit
    fit.reasons.append(_sentence(route_label(route_name, region_name)))
    if route_name in {"remote_unclear", "europe_contract", "emea"}:
        fit.gaps.append(f"check of werken vanuit {region_name} mag (contractor/EOR)")
    if route_name not in {"region_onsite", "region_remote"} and US_HOURS.search(f"{job.location_raw}\n{(job.description or '')[:4000]}"):
        route_points = max(0.0, route_points - 12.0)
        fit.gaps.append(f"werkt op Amerikaanse tijden (avond/nacht in {region_name})")

    name, weight = family(job, settings)
    fit.family = name
    role_points = round(25.0 * weight, 1)
    if name:
        fit.reasons.append(f"Rol: {FAMILY_LABEL.get(name, name)}")
    else:
        fit.gaps.append("functietitel valt buiten je doelrollen")

    level_points = {"target_hbo": 15.0, "stretch_hbo": 11.0, "unknown": 10.0, "below_target": 4.0, "too_senior": 0.0}.get(job.career_level, 10.0)
    if required_years is not None and required_years >= settings.experience_penalty_years:
        level_points = max(0.0, level_points - 6.0)
        fit.gaps.append(f"vraagt {required_years}+ jaar ervaring")
    if SENIOR_ACCOUNTS.search(job.title or ""):
        level_points = max(0.0, level_points - 8.0)
        fit.gaps.append("enterprise/strategische accounts: meestal een senior rol")

    salary_points, salary_reason, salary_gap, salary_reject = salary(job, route_name, config)
    if salary_reject:
        fit.reject = salary_reject
        return fit
    if salary_reason:
        fit.reasons.append(_sentence(salary_reason))
    if salary_gap:
        fit.gaps.append(salary_gap)

    fit.training = bool(TRAINING.search(f"{job.title}\n{(job.description or '')[:8000]}"))
    training_points = settings.training_points if fit.training else 0.0
    if fit.training:
        fit.reasons.append("Opleiding of training inbegrepen")

    fit.parts = {"route": route_points, "role": role_points, "level": level_points, "salary": salary_points, "training": training_points}
    fit.score = round(min(100.0, sum(fit.parts.values())), 1)
    return fit
