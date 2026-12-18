import pytest

from src.pipeline.filters import apply_filters, job_area, work_areas
from src.pipeline.normalize import normalize_row
from src.sources.ats_scrapers_source import scope_sql
from src.sources.job_boards import JobBoardsSource, region_queries

DESCRIPTION = ("You will implement our SaaS platform for new customers, run onboarding sessions, improve processes "
               "and work closely with operations. English required.")


def job(title="Implementation Specialist", location="Singapore", is_remote=None, country=None):
    row = {"url": f"https://example.test/{abs(hash((title, location, is_remote)))}", "title": title, "company": "Example",
           "ats_type": "greenhouse", "ats_id": title + location, "location": location, "description": DESCRIPTION}
    if is_remote is not None:
        row["is_remote"] = is_remote
    if country:
        row["country_iso"] = country
    return normalize_row(row)


def with_areas(config, *areas):
    return config.model_copy(update={"work_areas": list(areas)})


def test_jobs_fall_in_the_right_area(config_v2):
    assert job_area(job(location="Singapore"), config_v2) == "region_onsite"
    assert job_area(job(location="Remote - Singapore", is_remote=True), config_v2) == "region_remote"
    assert job_area(job(location="Anywhere in the World", is_remote=True), config_v2) == "remote_anywhere"
    assert job_area(job(location="Rotterdam, Netherlands", country="NL"), config_v2) == "nl"


def test_a_regional_job_is_kept_when_the_region_is_chosen_and_not_judged_by_dutch_office_rules(config_v2):
    kept = apply_filters(job(), with_areas(config_v2, "nl", "region_onsite"))
    assert "work area" not in (kept.filter_reason or "")
    assert "on-site countries" not in (kept.filter_reason or "") and "office_requirement" not in (kept.filter_reason or "")


def test_areas_you_switch_off_are_filtered_out(config_v2):
    assert apply_filters(job(), with_areas(config_v2, "nl", "remote_eu")).filter_reason == "work area region_onsite not in search profile"
    dutch = job(location="Rotterdam, Netherlands", country="NL")
    assert apply_filters(dutch, with_areas(config_v2, "remote_anywhere")).filter_reason == "work area nl not in search profile"


@pytest.mark.parametrize("areas, kept", [
    (("remote_nl",), True),           # a worldwide-remote job also suits someone living in the Netherlands
    (("remote_anywhere",), True),
    (("region_onsite",), False),
])
def test_worldwide_remote_jobs_follow_the_remote_choices(config_v2, areas, kept):
    result = apply_filters(job(location="Anywhere in the World", is_remote=True), with_areas(config_v2, *areas))
    assert ("work area" not in (result.filter_reason or "")) == kept


def test_default_areas_follow_the_region_switch(config_v2):
    off = config_v2.model_copy(update={"work_areas": None, "target_region": config_v2.target_region.model_copy(update={"enabled": False})})
    on = config_v2.model_copy(update={"work_areas": None, "target_region": config_v2.target_region.model_copy(update={"enabled": True})})
    assert "region_onsite" not in work_areas(off) and "region_onsite" in work_areas(on)


def test_sources_read_the_region_only_when_it_is_chosen(config_v2):
    columns = {"location", "country_iso", "region", "is_remote"}
    region = config_v2.target_region
    assert "'SG'" in scope_sql(columns, region) and "'SG'" not in scope_sql(columns, None)
    assert "singapore" in scope_sql(columns, region)


def test_job_boards_search_the_target_region_on_the_configured_boards(config_v2):
    calls = []

    class Frame:
        def to_dict(self, _):
            return []

    def scrape(site_name, search_term, **options):
        calls.append((site_name[0], options.get("location")))
        return Frame()

    JobBoardsSource(scrape=scrape).fetch(with_areas(config_v2, "nl", "region_onsite"))
    region_sites = {site for site, location in calls if location and "Singapore" in location}
    assert region_sites == {"indeed", "linkedin"} and region_queries(config_v2)
    calls.clear()
    JobBoardsSource(scrape=scrape).fetch(with_areas(config_v2, "nl"))
    assert not any(location and "Singapore" in location for _, location in calls)


def test_roles_reserved_for_nationals_are_filtered_out(config_v2):
    result = apply_filters(job(title="Cybersecurity Engineer (Singapore Citizens Only)"), with_areas(config_v2, "region_onsite"))
    assert result.filter_reason == "reserved for nationals"


def test_without_the_netherlands_no_dutch_jobs_are_read_but_remote_asia_and_middle_east_are(config_v2):
    columns = {"location", "country_iso", "region", "is_remote"}
    with_nl, without_nl = scope_sql(columns, config_v2.target_region, nl=True), scope_sql(columns, config_v2.target_region, nl=False)
    assert "= 'NL'" in with_nl and "= 'NL'" not in without_nl
    assert "apac" in without_nl and "middle east" in without_nl


def test_job_boards_skip_dutch_searches_when_the_netherlands_is_off(config_v2):
    from src.sources.job_boards import JobBoardsSource
    calls = []

    class Frame:
        def to_dict(self, _):
            return []

    def scrape(**kwargs):
        calls.append(kwargs)
        return Frame()

    remote_only = config_v2.model_copy(update={"work_areas": ["remote_anywhere", "region_onsite"]})
    JobBoardsSource(scrape=scrape).fetch(remote_only)
    assert calls and not any(c.get("location") == "Netherlands" for c in calls)


def test_the_target_region_is_configuration_not_built_in(config_v2):
    """Another region works with nothing but a different `target_region` block."""
    portugal = config_v2.model_copy(update={"work_areas": ["region_onsite"], "target_region": config_v2.target_region.model_copy(
        update={"name": "Portugal", "country_codes": ["PT"], "location_terms": ["lisbon", "porto", "portugal"], "currency": "EUR"})})
    assert job_area(job(location="Lisbon, Portugal"), portugal) == "region_onsite"
    assert job_area(job(location="Singapore"), portugal) == "nl"  # no longer inside the configured region
    assert "'PT'" in scope_sql({"location", "country_iso"}, portugal.target_region)
    off = config_v2.model_copy(update={"target_region": config_v2.target_region.model_copy(update={"enabled": False})})
    assert job_area(job(location="Singapore"), off) != "region_onsite"
