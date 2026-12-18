import pytest

from src.pipeline.filters import _region_locked, apply_filters
from src.pipeline.normalize import normalize_row


def job(title, location="Anywhere in the World", description="Customer onboarding and SaaS implementation for B2B customers."):
    return normalize_row({"url": f"https://example.test/{abs(hash((title, location)))}", "title": title, "company": "Example",
                          "ats_type": "ashby", "ats_id": title, "location": location, "description": description})


@pytest.mark.parametrize("title, location", [
    ("Customer Success Manager - AMER", "Remote"),
    ("Customer Success Manager, Canada (Toronto)", "Anywhere in the World"),
    ("Customer Success Manager, Enterprise (Missouri Valley)", "Anywhere in the World"),
    ("Manager, Account Executives - Remote (anywhere in the U.S.)", "Anywhere in the World"),
    ("Implementation Consultant", "Hybrid - Lahore"),
    ("Customer Onboarding Specialist", "Buenos Aires"),
    ("Onboarding Specialist APAC", "Remote"),
    ("Business Development Manager - VIC", "Remote"),
    ("Account Manager - UK", "Remote"),
    ("Customer Success Manager", "London, United Kingdom"),
    ("Product Operations Manager", "Riyadh, Riyadh Province, Saudi Arabia"),
])
def test_jobs_locked_outside_europe_are_flagged(title, location):
    assert _region_locked(job(title, location))


@pytest.mark.parametrize("title, location", [
    ("Customer Success Manager", "Anywhere in the World"),
    ("Customer Success Manager - EMEA", "Remote"),
    ("Implementation Specialist (EMEA & AMER)", "Remote"),
    ("Functioneel Beheerder Burgerzaken", "Rotterdam"),
    ("Implementation Consultant", "Amsterdam, Netherlands"),
    ("Product Operations Analyst", "Remote - Europe"),
    ("Customer Success Manager", "Remote"),
    ("Customer Success Manager - EU (UK / Europe time zones)", "Remote"),
])
def test_european_or_unrestricted_jobs_stay(title, location):
    assert _region_locked(job(title, location)) is None


def test_filter_rejects_with_a_readable_reason(config_v2):
    result = apply_filters(job("Customer Success Manager - AMER", "Remote"), config_v2)
    assert result.filter_result == "structural_reject"
    assert "region lock" in result.filter_reason


@pytest.mark.parametrize("text, rejected", [
    ("Requirements: fluency in English and Sinhala or Tamil.", True),
    ("You are fluent in English and Russian.", True),
    ("Fluent English; Spanish is a plus.", False),
    ("Fluency in both Dutch and English (written and verbal).", False),
    ("Proficiency in Japanese is an advantage.", False),
])
def test_language_requirements_outside_dutch_and_english(config_v2, text, rejected):
    from src.pipeline.filters import _required_foreign_language
    prefs = config_v2.preferences.model_copy(update={"accepted_languages": ["dutch", "english"]})  # as in the live profile
    config = config_v2.model_copy(update={"preferences": prefs})
    assert (_required_foreign_language(job("Customer Success Manager", "Remote", text), config) is not None) == rejected
