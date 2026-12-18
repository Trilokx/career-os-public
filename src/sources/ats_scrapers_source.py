from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import duckdb
import httpx

from src.config.models import JobSearchConfig

log = logging.getLogger(__name__)
MANIFEST_URL = "https://storage.stapply.ai/jobhive/v1/manifest.json"
# Every provider in the hosted manifest is read, except boards that only serve markets this search never targets.
EXCLUDED_PROVIDERS = {
    "arbetsformedlingen", "bundesagentur", "jobbankca", "jobsch", "gupy", "getonbrd", "programathor", "manfred", "wanted",
    "herp", "hrmos", "beisen", "beisen_legacy", "moka", "keka", "darwinbox", "mercor",
}
# EURES carries the Dutch public employment service feed (UWV/werk.nl): by far the largest Dutch source.
PROVIDER_CAP = {"eures": 1500}
DEFAULT_CAP = 400
EUROPE = ("NL", "BE", "DE", "LU", "FR", "IE", "GB", "ES", "PT", "IT", "AT", "CH", "DK", "SE", "NO", "FI", "PL", "CZ", "SK",
          "HU", "RO", "BG", "GR", "HR", "SI", "EE", "LV", "LT", "CY", "MT")
def scope_sql(columns: set[str], target=None, nl: bool = True) -> str:
    """Dutch jobs (when `nl`), plus remote jobs open to Europe, the Middle East, Asia or anyone. Providers differ in
    columns and types, so this adapts."""
    def col(name: str) -> str:
        return f"lower(cast({name} as varchar))" if name in columns else "''"
    location, country, region = col("location"), (f"upper(cast(country_iso as varchar))" if "country_iso" in columns else "''"), col("region")
    remote_flag = f"coalesce({col('is_remote')}, '') IN ('true', '1', 'yes')"
    europe = ", ".join(repr(c) for c in EUROPE)
    # The target region, on site or remote, when the search profile includes it (`target` is its config block).
    region_clause = ""
    if target is not None:
        codes = ", ".join(repr(re.sub(r"[^A-Z]", "", c.upper())) for c in target.country_codes if c.strip())
        terms = "|".join(t for t in (re.sub(r"[^a-z0-9 ]", "", x.lower()).strip() for x in target.location_terms) if t)
        region_clause = (f"OR {country} IN ({codes}) " if codes else "") + (
            f"OR coalesce({location}, '') SIMILAR TO '.*({terms}).*'" if terms else "")
    dutch = f"{country} = 'NL' OR coalesce({location}, '') SIMILAR TO '.*(netherlands|nederland).*'" if nl else "FALSE"
    regions = "europe|emea|mena|middle east|gcc|apac|asia"
    return f"""(
  {dutch} {region_clause}
  OR (({remote_flag} OR coalesce({location}, '') SIMILAR TO '.*(remote|anywhere|worldwide|work from home).*')
      AND (coalesce({country}, '') IN ('', {europe}) OR coalesce({region}, '') SIMILAR TO '.*({regions}).*'
           OR coalesce({location}, '') SIMILAR TO '.*(anywhere|worldwide|global|{regions}).*'))
)"""
# EURES gives Dutch locations as NUTS-3 regions ("NL (NL33C)"); the main town lets the commute check work.
NUTS3_TOWN = {
    "NL111": "Winschoten", "NL112": "Delfzijl", "NL113": "Groningen", "NL124": "Leeuwarden", "NL125": "Sneek", "NL126": "Heerenveen",
    "NL131": "Assen", "NL132": "Emmen", "NL133": "Meppel", "NL211": "Zwolle", "NL212": "Deventer", "NL213": "Enschede",
    "NL221": "Apeldoorn", "NL224": "Tiel", "NL225": "Doetinchem", "NL226": "Arnhem", "NL230": "Almere", "NL310": "Utrecht",
    "NL321": "Den Helder", "NL323": "Beverwijk", "NL324": "Haarlem", "NL325": "Zaandam", "NL327": "Hilversum", "NL328": "Alkmaar",
    "NL329": "Amsterdam", "NL331": "Leiden", "NL332": "Den Haag", "NL333": "Delft", "NL334": "Gouda", "NL335": "Rotterdam",
    "NL336": "Dordrecht", "NL337": "Leiden", "NL33A": "Dordrecht", "NL33B": "Gouda", "NL33C": "Rotterdam", "NL341": "Terneuzen",
    "NL342": "Middelburg", "NL411": "Breda", "NL412": "Tilburg", "NL413": "'s-Hertogenbosch", "NL414": "Eindhoven",
    "NL421": "Venlo", "NL422": "Roermond", "NL423": "Maastricht",
}
NUTS_LOCATION = re.compile(r"^\s*NL\s*(?:\((NL[0-9A-C]{3})\))?\s*$")


def dutch_location(location: str | None) -> str | None:
    """'NL (NL33C)' -> 'Rotterdam, Nederland'; 'NL' -> 'Nederland'; anything else unchanged."""
    match = NUTS_LOCATION.match(location or "")
    if not match:
        return location
    town = NUTS3_TOWN.get(match.group(1) or "")
    return f"{town}, Nederland" if town else "Nederland"


@dataclass(frozen=True)
class SourceResult:
    rows: list[dict[str, Any]]
    errors: list[str]
    manifest: dict[str, Any]


class AtsScrapersHostedSource:
    """Thin query layer over ats-scrapers' public per-provider Parquet artifacts."""

    def __init__(self, timeout: float = 25.0) -> None:
        self.timeout = timeout

    def fetch(self, config: JobSearchConfig, limit: int, provider: str | None = None) -> SourceResult:
        with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0), follow_redirects=True, headers={"User-Agent": "career-os-radar/1.0"}) as client:
            response = self._manifest_with_retry(client)
            manifest = response.json()
        available = manifest.get("by_ats", {})
        providers = [provider] if provider else sorted(p for p in available if p not in EXCLUDED_PROVIDERS)
        terms = self._query_terms(config)
        from src.pipeline.filters import work_areas
        areas = work_areas(config)
        region_cfg = config.target_region if areas & {"region_onsite", "region_remote"} and config.target_region else None
        nl = "nl" in areas
        rows: list[dict[str, Any]] = []
        errors: list[str] = []
        conn = duckdb.connect(database=":memory:")
        conn.execute("SET http_timeout=30000")
        for name in providers:
            if name not in available:
                errors.append(f"{name}: not present in hosted manifest")
                continue
            url = available[name].get("parquet")
            if not url:
                errors.append(f"{name}: no parquet artifact")
                continue
            try:
                # Terms come from the validated search profile. Parameters keep the query data-only.
                where = " OR ".join("lower(coalesce(title,'')) LIKE ? OR lower(coalesce(description,'')) LIKE ?" for _ in terms)
                title_rank = " + ".join("CASE WHEN lower(coalesce(title,'')) LIKE ? THEN 1 ELSE 0 END" for _ in terms)
                params: list[Any] = [url]
                for term in terms:
                    params.extend([f"%{term}%", f"%{term}%"])
                params.extend(f"%{term}%" for term in terms)
                params.append(max(limit, PROVIDER_CAP.get(name, DEFAULT_CAP)))
                # Best title matches first, then the newest; scope keeps the read to Dutch and Europe-open remote jobs.
                columns = {d[0] for d in conn.execute("SELECT * FROM read_parquet(?) LIMIT 0", [url]).description}
                newest = "posted_at DESC NULLS LAST" if "posted_at" in columns else "1"
                query = (f"SELECT * FROM read_parquet(?) WHERE {scope_sql(columns, region_cfg, nl)} AND ({where}) "
                         f"ORDER BY ({title_rank}) DESC, {newest} LIMIT ?")
                result = self._query_with_retry(conn, query, params)
                cols = [d[0] for d in result.description]
                for values in result.fetchall():
                    row = dict(zip(cols, values, strict=True))
                    if "location" in row:
                        row["location"] = dutch_location(row["location"])
                    if not row.get("company") and name == "eures":
                        row["company"] = "Werkgever onbekend (EURES)"
                    rows.append(row)
            except Exception as exc:
                msg = f"{name}: {type(exc).__name__}: {str(exc)[:240]}"
                log.warning("Source failed: %s", msg)
                errors.append(msg)
        return SourceResult(rows, errors, manifest)

    @staticmethod
    def _manifest_with_retry(client: httpx.Client) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = client.get(MANIFEST_URL)
                if response.status_code not in {408, 429} and response.status_code < 500:
                    response.raise_for_status()
                    return response
                last_error = httpx.HTTPStatusError(f"Manifest returned retryable HTTP {response.status_code}", request=response.request, response=response)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                last_error = exc
            if attempt < 2:
                time.sleep(0.5 * (2**attempt))
        assert last_error is not None
        raise RuntimeError(f"Hosted source manifest failed after 3 attempts: {last_error}") from last_error

    @staticmethod
    def _query_with_retry(conn: duckdb.DuckDBPyConnection, query: str, params: list[Any]) -> duckdb.DuckDBPyConnection:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return conn.execute(query, params)
            except Exception as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(0.5 * (2**attempt))
        assert last_error is not None
        raise last_error

    @staticmethod
    def _query_terms(config: JobSearchConfig) -> list[str]:
        # Derive all discovery terms at runtime; no personal criteria live here.
        phrases = config.roles.primary + config.roles.secondary + config.roles.domains
        if config.career_tracks:
            for track in config.career_tracks.model_dump().values():
                if isinstance(track, dict):
                    phrases.extend(track.get("titles", []))
                    phrases.extend(track.get("query_families", []))
        if config.target_region and config.target_region.enabled:
            phrases.extend(config.target_region.search_queries)
        terms = {phrase.lower().strip() for phrase in phrases if phrase and phrase.strip()}
        terms.update(
            token
            for phrase in phrases
            for token in phrase.lower().split()
            if len(token) >= 5
        )
        return sorted(terms)
