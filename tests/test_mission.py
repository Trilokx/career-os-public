"""Mission matching: is a job workable from the target region, does the role fit, and is the score explainable?"""
import pytest

from src.config.models import MissionMatching
from src.pipeline.filters import apply_filters
from src.pipeline.mission import route
from src.pipeline.normalize import normalize_row

FAMILIES = {"implementation_onboarding": 1.0, "immigration_mobility": 1.0, "functional_application": 0.9,
            "government_services": 0.9, "business_process": 0.8, "recruitment": 0.8, "customer_success": 0.6,
            "operations": 0.6, "sales_quota": 0.2}


@pytest.fixture
def mission(config_v2):
    config = config_v2.model_copy(deep=True)
    config.mission_matching = MissionMatching(enabled=True, role_families=FAMILIES, exclude_companies=["okx"])
    config.career_level.experience_reject_years = 5
    return config


def job(title, location, description="We help teams ship faster.", **extra):
    row = {"url": f"https://jobs.example/{abs(hash((title, location, description))) % 10**8}", "title": title,
           "company": extra.pop("company", "Example"), "ats_type": "ashby", "ats_id": title, "location": location,
           "description": description, **extra}
    return normalize_row(row)


def test_worldwide_implementation_role_is_a_strong_explained_candidate(mission):
    result = apply_filters(job("Implementation Specialist", "Remote - Worldwide"), mission)
    assert result.filter_result == "candidate" and result.mission_route == "anywhere"
    assert result.mission_family == "implementation_onboarding"
    assert result.mission_score >= 75 and result.priority_score == result.mission_score
    assert any("wereldwijd" in r.lower() for r in result.mission_reasons) and any(r.startswith("Rol:") for r in result.mission_reasons)
    assert "salaris niet vermeld" in result.mission_gaps
    assert set(result.ranking_components) == {"route", "role", "level", "salary", "training"}


@pytest.mark.parametrize("title, location", [
    ("Customer Success Manager", "Remote - United States"),
    ("Customer Success Manager - Canada", "Remote"),
    ("Federal Account Manager", "Anywhere in the World"),
    ("Implementation Specialist", "Hybrid - Rotterdam, Netherlands"),
    ("Onboarding Specialist", "Berlin, Germany"),
])
def test_jobs_that_cannot_be_done_from_the_region_are_rejected_with_the_reason(mission, title, location):
    result = apply_filters(job(title, location), mission)
    assert result.filter_result == "structural_reject"
    assert result.filter_reason.startswith("niet werkbaar vanuit Singapore")


def test_emea_remote_counts_but_flags_the_contractor_question(mission):
    result = apply_filters(job("Customer Onboarding Specialist - EMEA", "Remote (EMEA)"), mission)
    assert result.filter_result == "candidate" and result.mission_route == "emea"
    assert any("contractor" in gap for gap in result.mission_gaps)


def test_customers_worldwide_in_the_text_does_not_make_a_job_worldwide(mission):
    plain = job("Implementation Specialist", "Remote", "We serve customers worldwide from our US office.")
    assert route(plain, mission) != "anywhere"


@pytest.mark.parametrize("pay, outcome", [("SGD 3,000 per month", "structural_reject"), ("SGD 7,000 per month", "candidate")])
def test_region_on_site_pay_is_checked_against_the_local_floor(mission, pay, outcome):
    result = apply_filters(job("Implementation Consultant", "Singapore", f"Salary {pay} plus visa."), mission)
    assert result.mission_route == "region_onsite" and result.filter_result == outcome
    if outcome == "candidate":
        assert any("SGD 7,000" in r for r in result.mission_reasons)
    else:
        assert "te laag" in result.filter_reason


def test_published_eur_salary_below_the_floor_rejects_and_above_scores(mission):
    low = apply_filters(job("Implementation Specialist", "Remote - Worldwide", salary_min=20000, salary_max=25000,
                            salary_currency="EUR"), mission)
    high = apply_filters(job("Implementation Specialist", "Remote - Worldwide", salary_min=50000, salary_max=60000,
                             salary_currency="EUR"), mission)
    assert low.filter_result == "structural_reject" and "te laag" in low.filter_reason
    assert high.filter_result == "candidate" and high.ranking_components["salary"] == 10


def test_training_is_a_plus_not_a_rejection(mission):
    plain = apply_filters(job("Operations Coordinator", "Remote - Worldwide"), mission)
    trained = apply_filters(job("Operations Coordinator", "Remote - Worldwide",
                                "Join our academy: full training and paid certifications."), mission)
    assert trained.training and not plain.training
    assert trained.mission_score == plain.mission_score + 10
    assert "Opleiding of training inbegrepen" in trained.mission_reasons


def test_quota_sales_senior_titles_and_low_paid_roles_do_not_pass(mission):
    sales = apply_filters(job("Business Development Manager", "Remote - Worldwide"), mission)
    senior = apply_filters(job("Sr. Implementation Specialist", "Remote - Worldwide"), mission)
    va = apply_filters(job("Virtual Assistant", "Remote - Worldwide"), mission)
    excluded = apply_filters(job("Implementation Specialist", "Remote - Worldwide", company="OKX"), mission)
    assert sales.filter_result == "relevance_reject" and "sales_quota" in sales.filter_reason
    assert senior.filter_result == "structural_reject"
    assert va.filter_result == "structural_reject" and "onder je vloer" in va.filter_reason
    assert excluded.filter_reason == "excluded company: okx"


def test_us_hours_lower_the_score_and_say_why(mission):
    normal = apply_filters(job("Implementation Specialist", "Remote - Worldwide"), mission)
    nights = apply_filters(job("Implementation Specialist", "Remote - Worldwide", "Work 9-5 EST with our team."), mission)
    assert nights.mission_score == normal.mission_score - 12
    assert any("Amerikaanse tijden" in gap for gap in nights.mission_gaps)


def test_mission_off_keeps_the_previous_behaviour(config_v2):
    assert config_v2.mission_matching.enabled is False
    result = apply_filters(job("Implementation Specialist", "Remote - Worldwide"), config_v2)
    assert result.mission_score is None
