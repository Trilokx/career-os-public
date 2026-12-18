"""Indeed and LinkedIn through JobSpy: the consumer boards the hosted ATS dataset does not cover.

Neither board offers a job-search API to individuals, so JobSpy reads their public search pages without an account.
That is against their terms of use; it stays one modest round a day, without proxies or tricks, and any failure
leaves the rest of the scan untouched. Indeed also carries many vacancies it takes over from Dutch boards and
employer sites (e.g. Nationale Vacaturebank).
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime
from typing import Any

from src.config.models import JobSearchConfig

from src.pipeline import region as tr

from .ats_scrapers_source import SourceResult

log = logging.getLogger(__name__)
SOURCE_NAME = "job-boards"


def queries(config: JobSearchConfig, limit: int) -> tuple[list[str], list[str]]:
    """(Dutch searches, remote searches) from the career-track titles, alternating between tracks so all are covered."""
    tracks = config.career_tracks.model_dump() if config.career_tracks else {}
    lists = [[t for t in (track or {}).get("titles", []) if t] for track in tracks.values() if isinstance(track, dict)]
    lists.append(list(config.roles.primary))
    seen: set[str] = set()
    ordered: list[str] = []
    for i in range(max((len(x) for x in lists), default=0)):
        for titles in lists:
            if i < len(titles) and titles[i].lower() not in seen:
                seen.add(titles[i].lower())
                ordered.append(titles[i])
    dutch = ordered[:limit]
    # Remote searches only make sense for roles that are commonly remote: the non-government tracks.
    remote_lists = [[t for t in (track or {}).get("titles", []) if t] for name, track in tracks.items()
                    if isinstance(track, dict) and name in {"tech_implementation", "commercial_b2b", "digital_process_business_ops"}]
    remote = [x[i] for i in range(max((len(x) for x in remote_lists), default=0)) for x in remote_lists if i < len(x)][: max(4, limit // 2)]
    return dutch, remote


def region_queries(config: JobSearchConfig, limit: int = 8) -> list[str]:
    """English titles from the non-government directions plus the profile's own target-region searches."""
    tracks = config.career_tracks.model_dump() if config.career_tracks else {}
    titles = [t for name in ("tech_implementation", "digital_process_business_ops", "commercial_b2b")
              for t in ((tracks.get(name) or {}).get("titles") or []) if t and t.isascii()]
    own = list(config.target_region.search_queries) if config.target_region else []
    seen: set[str] = set()
    return [q for q in own + titles if not (q.lower() in seen or seen.add(q.lower()))][:limit]


def region_boards(config: JobSearchConfig) -> list[str]:
    region = tr.active(config)
    return [b for b in (region.boards if region else []) if b in {"indeed", "linkedin", "bayt", "glassdoor", "google"}]


def board_options(site: str, config: JobSearchConfig) -> dict[str, Any]:
    region = config.target_region
    where = region.board_location or region.name
    if site == "indeed":
        return dict(location=where, country_indeed=region.indeed_country or where.lower(), results_wanted=30)
    if site == "linkedin":
        return dict(location=where, results_wanted=20, fetch_description=True)
    return dict(location=where, results_wanted=30)


def board_row(job: dict[str, Any], config: JobSearchConfig | None = None) -> dict[str, Any]:
    location = str(job.get("location") or "")
    dutch = location.endswith((", NL", "Netherlands", "Nederland"))
    region = tr.active(config)
    in_region = bool(region) and tr.in_region(None, location, config)
    posted = job.get("date_posted")
    if isinstance(posted, (date, datetime)):
        posted = posted.isoformat()
    def number(value):
        try:
            return float(value) if value is not None and str(value) != "nan" else None
        except (TypeError, ValueError):
            return None
    return {
        "url": job.get("job_url"),
        "apply_url": job.get("job_url_direct") or job.get("job_url"),
        "title": str(job.get("title") or "").strip(),
        "company": str(job.get("company") or "").strip() or "Onbekend",
        "ats_type": str(job.get("site") or "board"),
        "ats_id": f"{job.get('site')}:{job.get('id')}",
        "location": location,
        "country": "NL" if dutch else (region.country_codes[0].upper() if in_region and region.country_codes else None),
        "description": str(job.get("description") or "")[:20000],
        "is_remote": bool(job.get("is_remote")) if str(job.get("is_remote")) != "nan" else None,
        "employment_type": job.get("job_type") if str(job.get("job_type")) != "nan" else None,
        "salary_min": number(job.get("min_amount")), "salary_max": number(job.get("max_amount")),
        "salary_currency": job.get("currency") if str(job.get("currency")) != "nan" else None,
        "posted_at": posted if str(posted) != "nan" else None,
        "raw": {"board": job.get("site"), "interval": job.get("interval") if str(job.get("interval")) != "nan" else None},
        "_discovery_source": SOURCE_NAME,
    }


def applicable(job: dict[str, Any]) -> bool:
    """A LinkedIn job counts only with a direct apply link to the employer; applying through LinkedIn is not an option."""
    if str(job.get("site")) != "linkedin":
        return True
    direct = str(job.get("job_url_direct") or "")
    return bool(direct) and direct != "nan" and "linkedin.com" not in direct


class JobBoardsSource:
    def __init__(self, scrape=None) -> None:
        self._scrape = scrape  # injectable for tests

    def fetch(self, config: JobSearchConfig) -> SourceResult:
        scrape = self._scrape
        if scrape is None:
            try:
                from jobspy import scrape_jobs as scrape
            except ImportError:
                return SourceResult([], ["job-boards: python-jobspy is not installed"], {})
        dutch, remote = queries(config, int(os.getenv("JOB_BOARDS_QUERIES", "12")))
        hours = int(os.getenv("JOB_BOARDS_HOURS_OLD", "72"))
        from src.pipeline.filters import work_areas
        areas = work_areas(config)
        regional = region_queries(config) if areas & {"region_onsite", "region_remote"} else []
        if "nl" not in areas:
            dutch = []  # Dutch on-site searches only when the profile includes working in the Netherlands
        plans = ([("indeed", term, dict(location="Netherlands", country_indeed="netherlands", results_wanted=40)) for term in dutch]
                 + [("linkedin", term, dict(location="Netherlands", results_wanted=20, fetch_description=True)) for term in dutch]
                 + [("linkedin", term, dict(location="European Union", is_remote=True, results_wanted=20, fetch_description=True))
                    for term in remote]
                 # Target region (search profile): the boards it lists, searched at its own location.
                 + [(site, term, board_options(site, config)) for site in region_boards(config) for term in regional])
        rows: list[dict[str, Any]] = []
        errors: list[str] = []
        blocked: set[str] = set()
        for site, term, options in plans:
            if site in blocked:
                continue
            try:
                frame = scrape(site_name=[site], search_term=term, hours_old=hours, **options)
                rows += [board_row(job, config) for job in frame.to_dict("records") if job.get("title") and job.get("job_url") and applicable(job)]
            except Exception as exc:  # a blocked or changed board must never stop the scan
                message = f"{site} '{term}': {type(exc).__name__}: {str(exc)[:160]}"
                log.warning("Job board failed: %s", message)
                errors.append(message)
                if "429" in str(exc) or "blocked" in str(exc).lower():
                    blocked.add(site)  # back off for the rest of this run
        return SourceResult(rows, errors, {"queries": len(plans)})
