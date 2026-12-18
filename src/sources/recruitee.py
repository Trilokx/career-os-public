from __future__ import annotations

import logging
from typing import Any

import httpx

from src.config.models import JobSearchConfig
from src.pipeline.models import EMPLOYER_SOURCE

from .ats_scrapers_source import SourceResult
from .government import _strip_html

log = logging.getLogger(__name__)


def configured_companies(config: JobSearchConfig) -> list[str]:
    """Recruitee career-site slugs from the criteria (employer_sources.recruitee), e.g. 'centric'."""
    sources = getattr(config, "employer_sources", None) or {}
    return [str(slug).strip().lower() for slug in sources.get("recruitee", []) if str(slug).strip()]


class RecruiteeSource:
    """Employers that publish their vacancies through Recruitee's public offers API."""

    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def fetch(self, config: JobSearchConfig) -> SourceResult:
        rows: list[dict[str, Any]] = []
        errors: list[str] = []
        companies = configured_companies(config)
        with httpx.Client(timeout=self.timeout, follow_redirects=True,
                          headers={"User-Agent": "career-os-radar/1.0 (personal job search)"}) as client:
            for slug in companies:
                try:
                    response = client.get(f"https://{slug}.recruitee.com/api/offers/")
                    response.raise_for_status()
                    offers = response.json().get("offers", [])
                    rows += [offer_row(o, slug) for o in offers if o.get("title")]
                    log.info("RECRUITEE %s offers=%s", slug, len(offers))
                except (httpx.HTTPError, ValueError) as exc:
                    errors.append(f"recruitee:{slug}: {type(exc).__name__}: {str(exc)[:200]}")
        return SourceResult(rows, errors, {"recruitee": companies})


def offer_row(offer: dict[str, Any], slug: str) -> dict[str, Any]:
    location = ", ".join(x for x in [offer.get("city"), offer.get("country")] if x)
    work_mode = "Volledig remote." if offer.get("remote") else "Hybride werken." if offer.get("hybrid") else ""
    description = "\n".join(x for x in [work_mode, _strip_html(offer.get("description") or ""),
                                        _strip_html(offer.get("requirements") or "")] if x)
    return {
        "url": offer.get("careers_url"),
        "apply_url": offer.get("careers_apply_url") or offer.get("careers_url"),
        "title": offer["title"].strip(),
        "company": (offer.get("company_name") or slug).strip(),
        "ats_type": "recruitee",
        "ats_id": f"{slug}:{offer.get('id')}",
        "location": location,
        "country": offer.get("country_code") or None,
        "description": description[:20000],
        "is_remote": bool(offer.get("remote")),
        "employment_type": offer.get("employment_type_code"),
        "posted_at": offer.get("published_at") or offer.get("created_at"),
        "raw": {"recruitee": slug, "hybrid": offer.get("hybrid"), "remote": offer.get("remote")},
        "_discovery_source": EMPLOYER_SOURCE,
    }
