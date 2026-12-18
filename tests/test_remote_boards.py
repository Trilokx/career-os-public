"""Remote boards: Himalayas asks only for jobs open to the target region; Remotive and Jobicy are read once and filtered."""
import httpx
import pytest

from src.config.models import MissionMatching
from src.pipeline.filters import apply_filters
from src.pipeline.normalize import normalize_row
from src.sources.remote_boards import RemoteBoardsSource, search_terms

FAMILIES = {"implementation_onboarding": 1.0, "immigration_mobility": 1.0, "recruitment": 0.8, "sales_quota": 0.2}


@pytest.fixture
def mission(config_v2):
    config = config_v2.model_copy(deep=True)
    config.mission_matching = MissionMatching(enabled=True, role_families=FAMILIES)
    return config


HIMALAYAS_JOB = {"title": "Implementation Specialist", "companyName": "Acme", "locationRestrictions": [],
                 "timezoneRestrictions": [0, 4], "description": "<p>Help customers go live.</p>", "minSalary": 4500,
                 "maxSalary": 5500, "salaryPeriod": "monthly", "currency": "USD", "pubDate": "1791487837",
                 "applicationLink": "https://himalayas.app/companies/acme/jobs/impl?utm_source=api",
                 "guid": "https://himalayas.app/companies/acme/jobs/impl"}
REGION_JOB = {**HIMALAYAS_JOB, "title": "Visa Coordinator", "locationRestrictions": ["Singapore", "Germany"],
           "guid": "https://himalayas.app/companies/acme/jobs/visa", "applicationLink": "https://acme.example/apply"}


def transport(seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "himalayas.app":
            return httpx.Response(200, json={"jobs": [HIMALAYAS_JOB, REGION_JOB]})
        if request.url.host == "remotive.com":
            return httpx.Response(200, json={"jobs": [
                {"id": 1, "url": "https://remotive.com/1", "title": "Recruiter", "company_name": "R",
                 "candidate_required_location": "Worldwide", "description": "Hiring globally."},
                {"id": 2, "url": "https://remotive.com/2", "title": "Senior Backend Engineer", "company_name": "R"}]})
        return httpx.Response(200, json={"jobs": [
            {"id": 3, "url": "https://jobicy.com/3", "jobTitle": "Immigration Specialist", "companyName": "J",
             "jobGeo": "EMEA", "jobDescription": "<p>Visas.</p>", "salaryMin": 50000, "salaryMax": 60000,
             "salaryCurrency": "EUR", "salaryPeriod": "yearly"}]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_terms_follow_the_strongest_families_and_skip_low_ones(mission):
    terms = search_terms(mission, 20)
    assert terms[:2] == ["implementation specialist", "immigration"]
    assert "recruiter" in terms and not any("sales" in t for t in terms)


def test_himalayas_is_asked_for_jobs_open_to_the_target_region_and_rows_score_on_the_mission(mission):
    seen = []
    result = RemoteBoardsSource(http=transport(seen), pause=lambda s: None).fetch(mission)
    himalayas = [r for r in seen if r.url.host == "himalayas.app"]
    assert himalayas and all(r.url.params["country"] == "SG" for r in himalayas)
    assert sum(r.url.host == "remotive.com" for r in seen) == 1 and sum(r.url.host == "jobicy.com" for r in seen) == 1
    titles = {r["title"] for r in result.rows}
    assert {"Implementation Specialist", "Visa Coordinator", "Recruiter", "Immigration Specialist"} <= titles
    assert "Senior Backend Engineer" not in titles  # filtered before it costs anything
    first = next(r for r in result.rows if r["title"] == "Implementation Specialist")
    assert first["apply_url"].endswith("utm_source=api") and first["salary_min"] == 54000  # monthly → yearly
    jobs = {r["title"]: apply_filters(normalize_row(r, "remote-boards"), mission) for r in result.rows}
    assert jobs["Implementation Specialist"].mission_route == "anywhere"
    assert jobs["Implementation Specialist"].filter_result == "candidate"
    assert jobs["Visa Coordinator"].mission_route == "region_remote"
    assert jobs["Immigration Specialist"].mission_route == "emea"


def test_a_failing_board_is_reported_without_stopping_the_others(mission):
    def handler(request):
        if request.url.host == "remotive.com":
            return httpx.Response(503)
        return httpx.Response(200, json={"jobs": []})
    result = RemoteBoardsSource(http=httpx.Client(transport=httpx.MockTransport(handler)), pause=lambda s: None).fetch(mission)
    assert any(e.startswith("remotive") for e in result.errors) and len(result.errors) == 1


def test_off_without_mission_matching(config_v2):
    result = RemoteBoardsSource(http=transport([]), pause=lambda s: None).fetch(config_v2)
    assert result.rows == [] and result.errors == []


def test_a_job_found_by_several_terms_is_kept_once(mission):
    result = RemoteBoardsSource(http=transport([]), pause=lambda s: None).fetch(mission)
    keys = [(r["ats_type"], r["ats_id"]) for r in result.rows]
    assert len(keys) == len(set(keys))
