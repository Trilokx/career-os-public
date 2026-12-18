from __future__ import annotations

import html
import json
import logging
import re
import time
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import httpx

from src.config.models import JobSearchConfig
from src.pipeline.filters import relevance_score
from src.pipeline.models import GOVERNMENT_SOURCE

from .ats_scrapers_source import SourceResult

log = logging.getLogger(__name__)
SOURCE_NAME = GOVERNMENT_SOURCE
# Same title threshold that apply_filters uses for relevance.
TITLE_GATE = 1.5


@dataclass(frozen=True)
class Portal:
    name: str
    # Either a sitemap of vacancy URLs, or a paginated listing page ({page} placeholder) linking to them.
    index: str
    # Vacancy URLs only; indexes also link to overview pages.
    vacancy_path: str
    listing: bool = False
    company: str = ""


# Each portal publishes schema.org JobPosting JSON-LD and allows crawling in robots.txt.
PORTALS = (
    Portal("werkenvoornederland", "https://www.werkenvoornederland.nl/sitemap-vacatures.xml", "/vacatures/"),
    Portal("gemeentebanen", "https://www.gemeentebanen.nl/sitemap-vacancies.xml", "/vacatures/"),
    Portal("denhaag", "https://werkenvoor.denhaag.nl/vacancy-sitemap.xml", "/vacature/", company="Gemeente Den Haag"),
    Portal("rotterdam", "https://www.werkenvoorrotterdam.nl/vacatures-zoeken?p={page}", "/banen/", listing=True,
           company="Gemeente Rotterdam"),
)
MAX_LISTING_PAGES = 15


class GovernmentJobsSource:
    """Dutch public-sector vacancies (Rijksoverheid and municipalities) that hosted ATS data never contains."""

    def __init__(self, timeout: float = 20.0, delay: float = 0.25, max_pages_per_portal: int = 120) -> None:
        self.timeout = timeout
        self.delay = delay
        self.max_pages_per_portal = max_pages_per_portal

    def fetch(self, config: JobSearchConfig) -> SourceResult:
        rows: list[dict[str, Any]] = []
        errors: list[str] = []
        headers = {"User-Agent": "career-os-radar/1.0 (personal job search; respects robots.txt)"}
        with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=10.0), follow_redirects=True, headers=headers) as client:
            for portal in PORTALS:
                try:
                    index = self._listing_urls(client, portal) if portal.listing else self._sitemap_urls(client, portal)
                    scored = [(slug_relevance(u, config), u) for u in index]
                    # Fetch only slugs that already pass the title gate, strongest first.
                    urls = [u for score, u in sorted(scored, key=lambda x: -x[0]) if score >= TITLE_GATE]
                    fetched = 0
                    for url in urls[: self.max_pages_per_portal]:
                        time.sleep(self.delay)
                        try:
                            row = parse_job_posting(client.get(url).text, url, portal.name, portal.company)
                        except httpx.HTTPError as exc:
                            log.warning("%s page failed: %s: %s", portal.name, url, exc)
                            continue
                        if row:
                            rows.append(row)
                            fetched += 1
                    log.info("GOV SOURCE %s matched=%s parsed=%s cap=%s", portal.name, len(urls), fetched, self.max_pages_per_portal)
                except Exception as exc:
                    msg = f"{portal.name}: {type(exc).__name__}: {str(exc)[:240]}"
                    log.warning("Source failed: %s", msg)
                    errors.append(msg)
        return SourceResult(rows, errors, {"portals": [p.name for p in PORTALS]})

    def _listing_urls(self, client: httpx.Client, portal: Portal) -> list[str]:
        base = re.match(r"https?://[^/]+", portal.index).group(0)
        seen: list[str] = []
        for page in range(1, MAX_LISTING_PAGES + 1):
            response = client.get(portal.index.format(page=page))
            response.raise_for_status()
            pattern = r'href="([^"#?]*' + re.escape(portal.vacancy_path) + r'[^"#?]*)"'
            links = [base + h if h.startswith("/") else h for h in re.findall(pattern, response.text)]
            new = [u for u in dict.fromkeys(links) if u not in seen]
            if not new:
                break
            seen += new
            time.sleep(self.delay)
        return seen

    @staticmethod
    def _sitemap_urls(client: httpx.Client, portal: Portal) -> list[str]:
        response = client.get(portal.index)
        response.raise_for_status()
        urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", response.text)
        return [u for u in urls if portal.vacancy_path in u and not u.rstrip("/").endswith("/vacatures")]


def slug_relevance(url: str, config: JobSearchConfig) -> float:
    """Title relevance of the vacancy slug, so pages that would fail the title gate are never fetched."""
    # The title slug is the last non-numeric path segment (Rotterdam appends numeric ids after it).
    segments = [seg for seg in url.split("?")[0].rstrip("/").split("/")[3:] if seg and not seg.isdigit()]
    title = (segments[-1] if segments else "").replace("-", " ")
    # Slugs transliterate diacritics (coördinator -> cooerdinator); restore the configured spelling.
    title = title.replace("cooerdin", "coördin")
    return relevance_score(SimpleNamespace(title=title, description=""), config)


def _strip_html(value: str) -> str:
    text = re.sub(r"<(?:br|/p|/li|/h\d)[^>]*>", "\n", value or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text)).strip()


def _lenient_posting(block: str) -> dict[str, Any] | None:
    """Some employer sites emit invalid JSON-LD (unescaped quotes in HTML). Recover the plain string fields."""
    if '"JobPosting"' not in block:
        return None
    fields = {k: (re.findall(r'"' + k + r'"\s*:\s*"((?:[^"\\]|\\.)*)"', block) or [None])[0]
              for k in ("title", "datePosted", "validThrough", "employmentType", "addressLocality")}
    if not fields["title"]:
        return None
    return {"@type": "JobPosting", **{k: v for k, v in fields.items() if k != "addressLocality"},
            "jobLocation": {"address": {"addressLocality": fields["addressLocality"]}}, "_lenient": True}


def parse_job_posting(page: str, url: str, portal: str, company: str = "") -> dict[str, Any] | None:
    posting = None
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            posting = posting or _lenient_posting(block)
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                posting = item
    if not posting or not posting.get("title"):
        return None
    org = posting.get("hiringOrganization") or {}
    address = ((posting.get("jobLocation") or {}).get("address") or {}) if isinstance(posting.get("jobLocation"), dict) else {}
    salary = ((posting.get("baseSalary") or {}).get("value") or {})
    period = str(salary.get("unitText") or "").upper()
    salary_line = ""
    if salary.get("minValue") or salary.get("maxValue"):
        # Dutch public pay is monthly and excludes holiday pay/IKB; keep it visible, not comparable to the annual floor.
        salary_line = f"Salaris: EUR {salary.get('minValue', '?')} - {salary.get('maxValue', '?')} per {'maand' if period == 'MONTH' else period.lower() or 'periode'}."
    identifier = posting.get("identifier")
    source_id = identifier.get("value") if isinstance(identifier, dict) else None
    if not source_id:
        source_id = next(iter(re.findall(r"/vacatures/(\d+)/", url)), None) or url.rstrip("/").rsplit("/", 1)[-1]
    body = str(posting.get("description") or "")
    if posting.get("_lenient") or len(_strip_html(body)) < 800:
        # The structured description is missing, unreadable or only a teaser: take the page's main content when it says more.
        main = re.search(r"<main[^>]*>(.*?)</main>", page, re.S | re.I)
        page_text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", main.group(1) if main else "", flags=re.S | re.I)
        if len(_strip_html(page_text)) > len(_strip_html(body)):
            body = page_text
    valid = posting.get("validThrough") or ""
    description = "\n".join(x for x in [salary_line, f"Sluitingsdatum: {valid[:10]}" if valid else "", _strip_html(body)[:20000]] if x)
    employment = posting.get("employmentType")
    return {
        "url": url,
        "apply_url": url,
        "title": html.unescape(str(posting["title"])).strip(),
        "company": str((org.get("name") if isinstance(org, dict) else "") or company or portal).strip(),
        "ats_type": portal,
        "ats_id": str(source_id),
        "location": ", ".join(x for x in [address.get("addressLocality"), address.get("addressRegion")] if x),
        "country": address.get("addressCountry") or "NL",
        "description": description,
        "employment_type": ", ".join(employment) if isinstance(employment, list) else employment,
        "posted_at": posting.get("datePosted"),
        "raw": {"valid_through": posting.get("validThrough"), "salary_min_month": salary.get("minValue"),
                "salary_max_month": salary.get("maxValue"), "portal": portal},
        "_discovery_source": SOURCE_NAME,
    }
