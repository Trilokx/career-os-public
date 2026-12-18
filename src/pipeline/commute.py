from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path

import httpx

from src.config.models import JobSearchConfig

from .models import GOVERNMENT_SOURCE, NormalizedJob

log = logging.getLogger(__name__)
# PDOK Locatieserver: the Dutch government's public geocoder for addresses and places.
PDOK_URL = "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free"
DUTCH_HINT = re.compile(r"\b(?:netherlands|nederland|holland|nl|nld)\b", re.I)


class PlaceGeocoder:
    """Resolves Dutch place names to coordinates, cached on disk so each place is looked up once."""

    def __init__(self, cache_path: Path, timeout: float = 10.0) -> None:
        self.cache_path = cache_path
        self.timeout = timeout
        try:
            self.cache: dict[str, list[float] | None] = json.loads(cache_path.read_text())
        except (OSError, ValueError):
            self.cache = {}

    def locate(self, place: str) -> tuple[float, float] | None:
        key = place.strip().lower()
        if key not in self.cache:
            self.cache[key] = self._lookup(place)
        value = self.cache[key]
        return (value[0], value[1]) if value else None

    def _lookup(self, place: str) -> list[float] | None:
        try:
            response = httpx.get(PDOK_URL, params={"q": place, "fq": "type:woonplaats", "rows": 1, "fl": "centroide_ll"},
                                 timeout=self.timeout)
            response.raise_for_status()
            docs = response.json().get("response", {}).get("docs", [])
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Geocoding failed for %r: %s", place, exc)
            return None
        match = re.match(r"POINT\(([-\d.]+) ([-\d.]+)\)", docs[0].get("centroide_ll", "")) if docs else None
        return [float(match.group(2)), float(match.group(1))] if match else None

    def save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.cache, indent=0, sort_keys=True))


def place_name(location: str) -> str:
    """First place in a location string: 'Naaldwijk, ZH' -> 'Naaldwijk', 'Den Haag (Rijnstraat 50)' -> 'Den Haag'."""
    first = re.split(r"[,(|/;]| - ", location or "")[0]
    return re.sub(r"\b(?:hybrid|hybride|remote|onsite|on-site)\b", "", first, flags=re.I).strip(" -")


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def annotate_commute(jobs: list[NormalizedJob], config: JobSearchConfig, geocoder: PlaceGeocoder) -> list[NormalizedJob]:
    """Attach an estimated one-way travel time from the configured home base to jobs located in the Netherlands."""
    location = config.location
    home = geocoder.locate(location.home_base) if location.home_base else None
    if not home:
        return jobs
    annotated = []
    for job in jobs:
        dutch = job.source == GOVERNMENT_SOURCE or str(job.country or "").upper() in {"NL", "NLD"} or DUTCH_HINT.search(job.location_raw or "")
        place = place_name(job.location_raw) if dutch else ""
        point = geocoder.locate(place) if place else None
        if point:
            # Straight-line estimate; configurable because door-to-door time depends on transport mode.
            minutes = round(location.commute_fixed_minutes + _km(home, point) * location.commute_minutes_per_km)
            job = job.model_copy(update={"commute_minutes": minutes})
        annotated.append(job)
    geocoder.save()
    return annotated
