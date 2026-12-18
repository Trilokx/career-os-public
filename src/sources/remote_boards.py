"""Remote job boards with official public APIs: Himalayas, Remotive and Jobicy.

- **Himalayas** searches per role with the target region's country code: only jobs open to someone living there (worldwide or
  explicitly including it), exactly the mission's question. Apply links are kept unchanged and the job page on
  Himalayas is the vacancy URL, as their API terms ask.
- **Remotive** asks for at most ~4 requests a day and **Jobicy** for modest use: one request each, filtered here.

All three are free, need no account and are read once a day; a failing board never stops the scan.
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import UTC, datetime
from typing import Any, Callable

import httpx

from src.config.models import JobSearchConfig
from src.pipeline import region as tr
from src.pipeline.mission import ROLE_FAMILIES

from .ats_scrapers_source import SourceResult
from .government import _strip_html

log = logging.getLogger(__name__)
SOURCE_NAME = "remote-boards"
USER_AGENT = "career-os/1.0 (personal job search)"
HIMALAYAS = "https://himalayas.app/jobs/api/search"
REMOTIVE = "https://remotive.com/api/remote-jobs"
JOBICY = "https://jobicy.com/api/v2/remote-jobs"

# Short search terms per role family (general taxonomy); the profile's family weights decide which are used.
QUERY_TERMS: dict[str, tuple[str, ...]] = {
    "implementation_onboarding": ("implementation specialist", "onboarding specialist", "implementation consultant"),
    "immigration_mobility": ("immigration", "visa", "global mobility"),
    "functional_application": ("application support", "functional analyst", "product specialist"),
    "government_services": ("government relations",),
    "business_process": ("business analyst", "operations analyst"),
    "recruitment": ("recruiter", "talent acquisition"),
    "customer_success": ("customer success",),
    "operations": ("operations coordinator",),
}


def search_terms(config: JobSearchConfig, limit: int) -> list[str]:
    """Terms of the profile's strongest role families first, round-robin, at most `limit`."""
    weights = config.mission_matching.role_families
    families = sorted((f for f in QUERY_TERMS if weights.get(f, 0) >= config.mission_matching.min_role_weight),
                      key=lambda f: -weights[f])
    ordered: list[str] = []
    for i in range(max((len(QUERY_TERMS[f]) for f in families), default=0)):
        ordered += [QUERY_TERMS[f][i] for f in families if i < len(QUERY_TERMS[f])]
    return ordered[:limit]


def title_matches(title: str, config: JobSearchConfig) -> bool:
    """Cheap pre-filter for the boards read in bulk: the title belongs to a family the profile counts."""
    text = " ".join(re.findall(r"[a-z0-9]+", (title or "").lower()))
    weights = config.mission_matching.role_families
    return any(re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", text)
               for family, phrases in ROLE_FAMILIES.items() if weights.get(family, 0) >= config.mission_matching.min_role_weight
               for p in phrases)


def _yearly(amount: Any, period: str | None) -> float | None:
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return value * {"monthly": 12, "month": 12, "weekly": 52, "daily": 220, "hourly": 1760}.get(str(period or "").lower(), 1)


def himalayas_row(job: dict[str, Any], config: JobSearchConfig | None = None) -> dict[str, Any]:
    allowed = [str(c) for c in job.get("locationRestrictions") or []]
    region = tr.active(config)
    names = [t.lower() for t in (region.location_terms if region else [])]
    in_region = any(n in c.lower() for c in allowed for n in names)
    if not allowed:
        location = "Remote - Worldwide"
    elif len(allowed) > 6:
        # A long country list reads as its first entry ("Afghanistan"); say what matters instead.
        location = f"Remote - {len(allowed)} countries" + (f" incl. {region.name}" if in_region else "")
    else:
        location = "Remote - " + ", ".join(allowed)
    published = job.get("pubDate")
    try:
        posted = datetime.fromtimestamp(int(published), UTC).isoformat() if published else None
    except (TypeError, ValueError):
        posted = None
    return {
        "url": job.get("guid") or job.get("applicationLink"),
        "apply_url": job.get("applicationLink"),
        "title": str(job.get("title") or "").strip(),
        "company": str(job.get("companyName") or "").strip() or "Onbekend",
        "ats_type": "himalayas",
        "ats_id": job.get("guid") or job.get("applicationLink"),
        "location": location,
        "country": region.country_codes[0].upper() if in_region and region.country_codes else None,
        "description": _strip_html(job.get("description") or job.get("excerpt") or "")[:20000],
        "is_remote": True,
        "employment_type": job.get("employmentType"),
        "salary_min": _yearly(job.get("minSalary"), job.get("salaryPeriod")),
        "salary_max": _yearly(job.get("maxSalary"), job.get("salaryPeriod")),
        "salary_currency": job.get("currency") if job.get("minSalary") or job.get("maxSalary") else None,
        "posted_at": posted,
        "raw": {"board": "himalayas", "timezones": job.get("timezoneRestrictions"), "seniority": job.get("seniority"),
                "expires": job.get("expiryDate")},
        "_discovery_source": SOURCE_NAME,
    }


def remotive_row(job: dict[str, Any]) -> dict[str, Any]:
    where = str(job.get("candidate_required_location") or "").strip()
    return {
        "url": job.get("url"), "apply_url": job.get("url"),
        "title": str(job.get("title") or "").strip(), "company": str(job.get("company_name") or "").strip() or "Onbekend",
        "ats_type": "remotive", "ats_id": str(job.get("id")),
        "location": f"Remote - {where}" if where else "Remote",
        "description": "\n".join(x for x in [f"Salary: {job['salary']}" if job.get("salary") else "",
                                             _strip_html(job.get("description") or "")] if x)[:20000],
        "is_remote": True, "employment_type": job.get("job_type"), "posted_at": job.get("publication_date"),
        "raw": {"board": "remotive", "category": job.get("category")}, "_discovery_source": SOURCE_NAME,
    }


def jobicy_row(job: dict[str, Any]) -> dict[str, Any]:
    where = str(job.get("jobGeo") or "").strip()
    return {
        "url": job.get("url"), "apply_url": job.get("url"),
        "title": str(job.get("jobTitle") or "").strip(), "company": str(job.get("companyName") or "").strip() or "Onbekend",
        "ats_type": "jobicy", "ats_id": str(job.get("id")),
        "location": f"Remote - {where}" if where else "Remote",
        "description": _strip_html(job.get("jobDescription") or job.get("jobExcerpt") or "")[:20000],
        "is_remote": True,
        "employment_type": ", ".join(job.get("jobType") or []) if isinstance(job.get("jobType"), list) else job.get("jobType"),
        "salary_min": _yearly(job.get("salaryMin"), job.get("salaryPeriod")),
        "salary_max": _yearly(job.get("salaryMax"), job.get("salaryPeriod")),
        "salary_currency": job.get("salaryCurrency") if job.get("salaryMin") or job.get("salaryMax") else None,
        "posted_at": job.get("pubDate"),
        "raw": {"board": "jobicy", "level": job.get("jobLevel")}, "_discovery_source": SOURCE_NAME,
    }


class RemoteBoardsSource:
    def __init__(self, http: httpx.Client | None = None, pause: Callable[[float], None] = time.sleep) -> None:
        self.http = http
        self.pause = pause

    def fetch(self, config: JobSearchConfig) -> SourceResult:
        if not config.mission_matching.enabled:
            return SourceResult([], [], {"remote_boards": "off (mission matching is off)"})
        client = self.http or httpx.Client(timeout=httpx.Timeout(25.0, connect=10.0), follow_redirects=True,
                                           headers={"User-Agent": USER_AGENT})
        rows: list[dict[str, Any]] = []
        errors: list[str] = []
        counts: dict[str, int] = {}
        terms = search_terms(config, int(os.getenv("REMOTE_BOARDS_QUERIES", "12")))
        region = tr.active(config)
        country = region.country_codes[0].upper() if region and region.country_codes else None
        for term in terms:
            try:
                response = client.get(HIMALAYAS, params={"q": term, "country": country, "sort": "recent"})
                if response.status_code == 429:
                    errors.append("himalayas: rate limited (429)")
                    break
                response.raise_for_status()
                found = [himalayas_row(j, config) for j in response.json().get("jobs") or [] if j.get("title")]
                rows += found
                counts["himalayas"] = counts.get("himalayas", 0) + len(found)
            except (httpx.HTTPError, ValueError) as exc:
                errors.append(f"himalayas '{term}': {type(exc).__name__}: {str(exc)[:160]}")
            self.pause(1.5)
        for name, url, params, key, make in (
            ("remotive", REMOTIVE, {}, "jobs", remotive_row),
            ("jobicy", JOBICY, {"count": 100}, "jobs", jobicy_row),
        ):
            try:
                response = client.get(url, params=params)
                response.raise_for_status()
                found = [make(j) for j in response.json().get(key) or []]
                found = [r for r in found if r["title"] and title_matches(r["title"], config)]
                rows += found
                counts[name] = len(found)
            except (httpx.HTTPError, ValueError) as exc:
                errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:160]}")
        # One job found by several search terms is still one job.
        unique: dict[str, dict[str, Any]] = {}
        for row in rows:
            unique.setdefault(f"{row['ats_type']}:{row['ats_id']}", row)
        log.info("REMOTE BOARDS %s unique=%s", counts, len(unique))
        return SourceResult(list(unique.values()), errors, {"remote_boards": counts, "terms": terms})
