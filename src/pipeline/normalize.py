from __future__ import annotations

import hashlib
import json
import math
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import NormalizedJob
from .remote import classify_remote

TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gh_src", "source", "ref"}


def canonicalize_url(url: str | None) -> str:
    if not url:
        return ""
    parts = urlsplit(str(url).strip())
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if k.lower() not in TRACKING))
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def canonical_key(company: str, title: str, canonical_url: str | None) -> str:
    """Stable cross-source identity: company + role + an ATS/employer URL when available."""
    def text(value: str) -> str:
        return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in value).split())

    url = canonicalize_url(canonical_url) if canonical_url else ""
    return "|".join((text(company), text(title), url))


def _float(value: Any) -> float | None:
    try:
        result = float(value)
        return None if math.isnan(result) else result
    except (TypeError, ValueError):
        return None


def normalize_row(row: dict[str, Any], source: str = "ats-scrapers-hosted") -> NormalizedJob:
    url = canonicalize_url(row.get("url") or row.get("apply_url"))
    apply = canonicalize_url(row.get("apply_url") or row.get("url")) or None
    provider = str(row.get("ats_type") or row.get("ats_provider") or "unknown")
    source_id = row.get("ats_id") or row.get("source_job_id")
    stable = f"{provider}:{source_id}" if source_id not in (None, "") else url
    job_id = hashlib.sha256(stable.encode()).hexdigest()[:32]
    raw = row.get("raw") or {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {"raw_text": raw[:5000]}
    location = str(row.get("location") or row.get("location_raw") or "")
    description = str(row.get("description") or "")
    remote_context = f"{row.get('title') or ''}\n{description}"
    remote_type, evidence = classify_remote(location, remote_context, row.get("is_remote"), raw)
    return NormalizedJob(
        job_id=job_id,
        canonical_url=url,
        apply_url=apply,
        source=source,
        ats_provider=provider,
        company=str(row.get("company") or "Unknown"),
        title=str(row.get("title") or "Untitled"),
        description=description,
        location_raw=location,
        country=row.get("country_iso") or row.get("country"),
        region=row.get("region"),
        remote_type=remote_type,
        remote_evidence=evidence,
        employment_type=row.get("employment_type") or row.get("commitment"),
        salary_min=_float(row.get("salary_min")),
        salary_max=_float(row.get("salary_max")),
        salary_currency=row.get("salary_currency"),
        published_at=row.get("posted_at") or row.get("published_at"),
        updated_at=row.get("updated_at"),
        source_job_id=str(source_id) if source_id not in (None, "") else None,
        raw_metadata=raw if isinstance(raw, dict) else {},
    )
