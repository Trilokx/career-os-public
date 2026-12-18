"""The optional target region from the search profile (`target_region`): which jobs are located there."""
from __future__ import annotations

import re
from functools import lru_cache

from src.config.models import JobSearchConfig, TargetRegionConfig

NATIONALS_GENERIC = ("nationals only", "citizens only", "citizen only")


def active(config: JobSearchConfig | None) -> TargetRegionConfig | None:
    region = getattr(config, "target_region", None) if config is not None else None
    return region if region is not None and region.enabled else None


def configured(config: JobSearchConfig | None) -> TargetRegionConfig | None:
    """The region block whether or not it is switched on (labels and pay floors still read from it)."""
    return getattr(config, "target_region", None) if config is not None else None


def label(config: JobSearchConfig | None) -> str:
    region = configured(config)
    return region.name if region else "de doelregio"


@lru_cache(maxsize=64)
def _pattern(terms: tuple[str, ...]) -> re.Pattern[str] | None:
    return re.compile(r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")\b", re.I) if terms else None


def location_pattern(region: TargetRegionConfig | None) -> re.Pattern[str] | None:
    return _pattern(tuple(t.lower() for t in region.location_terms if t.strip())) if region else None


def country_match(country: str | None, region: TargetRegionConfig | None) -> bool:
    return bool(region) and str(country or "").upper() in {c.upper() for c in region.country_codes}


def in_region(country: str | None, location: str | None, config: JobSearchConfig | None) -> bool:
    region = active(config)
    if region is None:
        return False
    pattern = location_pattern(region)
    return country_match(country, region) or bool(pattern and pattern.search(location or ""))


def nationals_only(title: str | None, config: JobSearchConfig | None) -> bool:
    region = active(config)
    terms = tuple(t.lower() for t in (region.nationals_only_terms if region else [])) + NATIONALS_GENERIC
    pattern = _pattern(terms)
    return bool(pattern and pattern.search(title or ""))
