import json
from types import SimpleNamespace

from src.cli import cap_longshots, select_for_review
from src.pipeline.filters import apply_filters
from src.pipeline.normalize import normalize_row
from src.sources.government import SOURCE_NAME, TITLE_GATE, parse_job_posting, slug_relevance


def page(posting):
    return f'<html><head><script type="application/ld+json">{json.dumps(posting)}</script></head></html>'


MUNICIPAL = {
    "@type": "JobPosting",
    "title": "Functioneel Beheerder Burgerzaken",
    "hiringOrganization": {"@type": "Organization", "name": "Gemeente Voorbeeld"},
    "jobLocation": {"address": {"addressLocality": "Voorbeeldstad", "addressRegion": "ZH", "addressCountry": "NL"}},
    "baseSalary": {"currency": "EUR", "value": {"unitText": "MONTH", "minValue": 3500, "maxValue": 5000}},
    "description": "<p>Je beheert de applicaties van <b>Burgerzaken</b>.</p><ul><li>Hybride werken</li></ul>",
    "employmentType": ["FULL_TIME"],
    "datePosted": "2026-09-29",
    "validThrough": "2026-10-10T20:00:00Z",
}


def test_job_posting_becomes_a_normalized_public_sector_job(config_v2):
    url = "https://www.gemeentebanen.nl/vacatures/12345/gemeente-voorbeeld/functioneel-beheerder-burgerzaken"
    row = parse_job_posting(page(MUNICIPAL), url, "gemeentebanen")

    assert row["ats_id"] == "12345" and row["company"] == "Gemeente Voorbeeld"
    assert "EUR 3500 - 5000 per maand" in row["description"] and "<p>" not in row["description"]
    job = apply_filters(normalize_row(row, row["_discovery_source"]), config_v2)
    assert job.source == SOURCE_NAME and job.ats_provider == "gemeentebanen"
    # Monthly public pay must not be compared with the annual floor.
    assert job.salary_signal == "unknown"
    assert job.filter_result == "candidate"


def test_pages_without_job_posting_are_ignored():
    assert parse_job_posting("<html>geen vacature</html>", "https://example.test/vacatures/x", "gemeentebanen") is None


def test_slug_prefilter_applies_title_gate_with_transliterated_diacritics(config_v2):
    base = "https://www.gemeentebanen.nl/vacatures/1/gemeente-x/"
    assert slug_relevance(base + "procescooerdinator-wmo", config_v2) >= TITLE_GATE
    assert slug_relevance(base + "functioneel-beheerder-burgerzaken", config_v2) >= TITLE_GATE
    assert slug_relevance(base + "senior-werkvoorbereider-civiel", config_v2) < TITLE_GATE


def test_reserved_slots_keep_rank_order_and_limit():
    jobs = [SimpleNamespace(job_id=f"ats{i}", source="ats") for i in range(5)]
    jobs += [SimpleNamespace(job_id=f"gov{i}", source=SOURCE_NAME) for i in range(3)]

    chosen = select_for_review(jobs, 4, SOURCE_NAME, 2)

    assert [j.job_id for j in chosen] == ["ats0", "ats1", "gov0", "gov1"]
    assert [j.job_id for j in select_for_review(jobs, 4, SOURCE_NAME, 0)] == ["ats0", "ats1", "ats2", "ats3"]


def test_longshot_cap_keeps_dutch_jobs_and_rank_order():
    jobs = [SimpleNamespace(job_id=f"int{i}", source="ats", employer_geo="international_other", country=None) for i in range(4)]
    jobs.insert(2, SimpleNamespace(job_id="nl", source="ats", employer_geo="netherlands", country="NL"))
    assert [j.job_id for j in cap_longshots(jobs, 2)] == ["int0", "int1", "nl"]
    assert len(cap_longshots(jobs, None)) == 5


def test_job_posting_inside_graph_and_invalid_json_ld_are_read():
    from src.sources.government import parse_job_posting
    graph = '<script type="application/ld+json">' + json.dumps({"@graph": [{"@type": "WebPage"}, {**MUNICIPAL, "title": "Informatieadviseur"}]}) + '</script>'
    assert parse_job_posting(graph, "https://werkenvoor.denhaag.nl/vacature/informatieadviseur/", "denhaag")["title"] == "Informatieadviseur"
    broken = ('<script type="application/ld+json">{"@type":"JobPosting","title":"Regelanalist","datePosted":"2026-10-02",'
              '"description":"<li style="margin:5px">regels</li>"}</script><main><p>Je stelt regels op.</p></main>')
    row = parse_job_posting(broken, "https://www.werkenvoorrotterdam.nl/banen/x/regelanalist/2680/45", "rotterdam", "Gemeente Rotterdam")
    assert row["title"] == "Regelanalist" and row["company"] == "Gemeente Rotterdam"
    assert "Je stelt regels op." in row["description"] and row["ats_id"] == "45"


def test_rotterdam_slug_skips_numeric_ids(config_v2):
    url = "https://www.werkenvoorrotterdam.nl/banen/international/functioneel-beheerder-burgerzaken/2680/45468036928"
    assert slug_relevance(url, config_v2) >= TITLE_GATE


def test_recruitee_offers_become_dutch_employer_rows():
    from types import SimpleNamespace
    from src.sources.recruitee import configured_companies, offer_row
    assert configured_companies(SimpleNamespace(employer_sources={"recruitee": [" Centric ", ""]})) == ["centric"]
    row = offer_row({"id": 7, "title": "Applicatieconsultant Burgerzaken", "city": "Gouda", "country": "Netherlands",
                     "country_code": "NL", "careers_url": "https://centric.recruitee.com/o/x", "hybrid": True,
                     "description": "<p>Implementeren bij gemeenten</p>"}, "centric")
    assert row["_discovery_source"] == "employer-nl" and row["ats_id"] == "centric:7"
    assert row["description"].startswith("Hybride werken.") and row["country"] == "NL"


def test_a_teaser_description_gives_way_to_the_full_page_text():
    import json as _json
    posting = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Adviseur BRP", "description": "Korte teaser.",
               "hiringOrganization": {"name": "Gemeente X"}}
    body = "Wat ga je doen? " + "Je adviseert over de basisregistratie personen. " * 40
    page = f'<html><script type="application/ld+json">{_json.dumps(posting)}</script><main><h2>Functie</h2><p>{body}</p></main></html>'
    row = parse_job_posting(page, "https://www.gemeentebanen.nl/vacatures/1/x/adviseur-brp", "gemeentebanen")
    assert "basisregistratie personen" in row["description"] and len(row["description"]) > 800
