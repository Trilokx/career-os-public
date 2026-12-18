from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import NormalizedJob


def _norm(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def deduplicate(jobs: list[NormalizedJob]) -> tuple[list[NormalizedJob], list[tuple[str, str, str]]]:
    unique: list[NormalizedJob] = []
    aliases: list[tuple[str, str, str]] = []
    by_source_id: dict[tuple[str, str], NormalizedJob] = {}
    by_url: dict[str, NormalizedJob] = {}
    by_key: dict[tuple[str, str, str], NormalizedJob] = {}
    # Provider result order is not a durable identity. Stable processing keeps the winner and
    # alias mapping reproducible, including the deliberately narrow fuzzy fallback below.
    for job in sorted(jobs, key=lambda value: (_norm(value.company), _norm(value.title), value.canonical_url, value.job_id)):
        winner = None
        reason = ""
        sid = (job.ats_provider, job.source_job_id or "")
        key = (_norm(job.company), _norm(job.title), _norm(job.location_raw))
        if sid[1] and sid in by_source_id:
            winner, reason = by_source_id[sid], "source_job_id"
        elif job.canonical_url and job.canonical_url in by_url:
            winner, reason = by_url[job.canonical_url], "canonical_url"
        elif key in by_key:
            winner, reason = by_key[key], "company_title_location"
        elif len(unique) < 2000:
            for prior in unique[-200:]:
                if _norm(prior.company) == key[0] and SequenceMatcher(None, _norm(prior.title), key[1]).ratio() >= 0.94:
                    winner, reason = prior, "fuzzy_company_title"
                    break
        if winner:
            aliases.append((winner.job_id, job.job_id, reason))
            continue
        unique.append(job)
        if sid[1]:
            by_source_id[sid] = job
        if job.canonical_url:
            by_url[job.canonical_url] = job
        by_key[key] = job
    return unique, aliases
