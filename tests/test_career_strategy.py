from src.pipeline.filters import apply_filters
from src.pipeline.models import GOVERNMENT_SOURCE
from src.pipeline.normalize import normalize_row
from src.sources.ats_scrapers_source import AtsScrapersHostedSource


def job(title, description="", location="Remote worldwide", **extra):
    row = {"url": f"https://example.test/{abs(hash(title))}", "title": title, "company": "Example",
           "ats_type": "ashby", "ats_id": str(abs(hash(title))), "location": location,
           "description": description}
    row.update(extra)
    return normalize_row(row)


def test_v2_query_terms_include_tracks_and_region(config_v2):
    terms = AtsScrapersHostedSource._query_terms(config_v2)
    assert "implementation specialist" in terms
    assert "procescoordinator" in terms
    assert "Singapore GovTech".lower() in terms
    assert "digital government" in terms


def test_track_a_role_is_target_hbo(config_v2):
    filtered = apply_filters(job("Implementation Specialist", "customer onboarding and SaaS configuration"), config_v2)
    assert filtered.career_track == "tech_implementation"
    assert filtered.career_level == "target_hbo"
    assert filtered.work_location_fit == "remote_global_confirmed"
    assert filtered.filter_result == "candidate"


def test_hybrid_one_day_is_excellent_and_three_days_rejected(config_v2):
    one_day = apply_filters(job("AI Operations", "Hybrid, one day per week in office", "Hybrid"), config_v2)
    three_days = apply_filters(job("AI Operations", "Hybrid, three days per week in office", "Hybrid"), config_v2)
    assert one_day.office_requirement == "<=1_day_week"
    assert one_day.work_location_fit == "hybrid_0_1_day"
    assert three_days.office_requirement == "3_days_week"
    assert three_days.filter_result == "structural_reject"


def test_public_sector_allows_three_office_days_but_not_four(config_v2):
    config_v2.location.public_sector_reject_office_days_per_week_gte = 4
    three = job("Functioneel Beheerder", "Je werkt drie dagen per week op kantoor", "Den Haag").model_copy(update={"source": GOVERNMENT_SOURCE})
    four = job("Functioneel Beheerder", "Je werkt 4 dagen per week op kantoor", "Den Haag").model_copy(update={"source": GOVERNMENT_SOURCE})
    private = job("Functioneel Beheerder", "Je werkt drie dagen per week op kantoor", "Den Haag")
    assert apply_filters(three, config_v2).filter_result == "candidate"
    assert apply_filters(three, config_v2).work_location_fit == "hybrid_3_days"
    assert apply_filters(four, config_v2).filter_result == "structural_reject"
    assert apply_filters(private, config_v2).filter_result == "structural_reject"


def test_below_target_signal_matches_whole_words_only(config_v2):
    quality = apply_filters(job("Kwaliteitsmedewerker Burgerzaken", "Kwaliteitscontrole BRP", "Den Haag"), config_v2)
    front = apply_filters(job("Medewerker Burgerzaken", "Baliewerk", "Den Haag"), config_v2)
    assert quality.career_level != "below_target"
    assert front.career_level == "below_target"


def test_below_target_admin_role_is_penalized(config_v2):
    filtered = apply_filters(job("Administratief Medewerker Burgerzaken", "Baliewerk en eenvoudige administratie", "Onsite"), config_v2)
    assert filtered.career_level == "below_target"
    assert filtered.filter_result == "structural_reject"


def test_target_region_role_gets_strategic_signal(config_v2):
    filtered = apply_filters(job("Implementation Consultant", "SaaS onboarding for Singapore GovTech clients", "Singapore"), config_v2)
    assert filtered.employer_geo == "target_region"
    assert filtered.region_strategic_value == "high"
    assert filtered.filter_result == "candidate"


def test_unknown_salary_does_not_reject(config_v2):
    filtered = apply_filters(job("Junior Business Analyst", "procesverbetering en stakeholder management", "Hybrid, 1 day per week in office"), config_v2)
    assert filtered.salary_signal == "unknown"
    assert filtered.filter_result == "candidate"


def test_salary_below_floor_requires_annual_period_evidence(config_v2):
    annual = apply_filters(job("AI Operations", "Annual gross salary EUR 30,000 per year", "Remote worldwide", salary_min=30000, salary_max=30000, salary_currency="EUR"), config_v2)
    unclear = apply_filters(job("AI Operations", "Monthly gross salary EUR 3,000", "Remote worldwide", salary_min=3000, salary_max=3000, salary_currency="EUR"), config_v2)
    assert annual.salary_signal == "below_floor"
    assert annual.filter_result == "structural_reject"
    assert unclear.salary_signal == "unknown"
    assert unclear.filter_result == "candidate"


def test_non_remote_jobs_must_be_in_configured_onsite_countries(config_v2):
    config_v2.location.onsite_countries = ["NL"]
    abroad = apply_filters(job("Implementation Specialist", "Office based team", "Berlin, Germany"), config_v2)
    dutch = apply_filters(job("Implementation Specialist", "Office based team", "Voorbeeldstad"), config_v2)
    remote = apply_filters(job("Implementation Specialist", "customer onboarding", "Remote worldwide"), config_v2)
    assert abroad.filter_result == "structural_reject"
    assert dutch.filter_result == "candidate"
    assert remote.filter_result == "candidate"


class FakeGeocoder:
    places = {"voorbeeldstad": (51.92, 4.48), "leidschendam": (52.08, 4.39), "maarssen": (52.14, 5.04)}

    def locate(self, place):
        return self.places.get(place.strip().lower())

    def save(self):
        pass


def commute_config(config):
    config.location.home_base = "Voorbeeldstad"
    config.location.commute_max_minutes = 45
    config.location.commute_max_minutes_low_office = 60
    return config


def test_commute_limits_depend_on_office_days(config_v2):
    from src.pipeline.commute import annotate_commute

    config = commute_config(config_v2)
    near, far_hybrid, far_one_day = annotate_commute([
        job("Functioneel Beheerder", "Hybride werken", "Leidschendam, ZH").model_copy(update={"source": GOVERNMENT_SOURCE}),
        job("Procesadviseur", "Hybride werken", "Maarssen, UT").model_copy(update={"source": GOVERNMENT_SOURCE}),
        job("Procesadviseur", "Je werkt een dag per week op kantoor", "Maarssen, UT").model_copy(update={"source": GOVERNMENT_SOURCE}),
    ], config, FakeGeocoder())
    assert near.commute_minutes < 45 and far_hybrid.commute_minutes > 45
    assert apply_filters(near, config).filter_result == "candidate"
    assert apply_filters(far_hybrid, config).filter_reason.startswith("estimated commute")
    assert apply_filters(far_one_day, config).filter_result == "candidate"


def test_dutch_home_working_days_are_not_read_as_office_days(config_v2):
    two_home = apply_filters(job("Functioneel Beheerder", "Je werkt twee dagen per week thuis", "Rotterdam"), config_v2)
    mostly_home = apply_filters(job("Functioneel Beheerder", "Tot 80% thuiswerken is mogelijk", "Rotterdam"), config_v2)
    assert two_home.office_requirement == "3_days_week"
    assert mostly_home.office_requirement == "<=1_day_week"
    assert mostly_home.ranking_components["home_work_signal"] == 0.3


def test_required_foreign_language_is_rejected(config_v2):
    config_v2.preferences.accepted_languages = ["dutch", "english"]
    italian = apply_filters(job("Customer Onboarding Specialist (Italian Speaking)", "customer onboarding"), config_v2)
    german = apply_filters(job("Implementation Specialist", "Fluent German is required for this role"), config_v2)
    dutch = apply_filters(job("Implementation Specialist", "Fluent Dutch is required"), config_v2)
    assert italian.filter_reason == "requires italian"
    assert german.filter_reason == "requires german"
    assert dutch.filter_result == "candidate"


def test_required_experience_penalizes_then_rejects(config_v2):
    config_v2.career_level.experience_penalty_years = 3
    config_v2.career_level.experience_reject_years = 7
    three = apply_filters(job("Functioneel Beheerder", "Minimaal 3 jaar ervaring met functioneel beheer"), config_v2)
    eight = apply_filters(job("Functioneel Beheerder", "At least 8 years of experience"), config_v2)
    assert three.filter_result == "candidate" and three.ranking_components["experience_gap"] == -0.4
    assert eight.filter_reason == "requires 8+ years experience"


def test_commercial_track_is_classified(config_v2):
    config_v2.career_tracks.commercial_b2b.titles = ["Accountmanager Overheid"]
    config_v2.career_tracks.commercial_b2b.weight = 0.25
    filtered = apply_filters(job("Accountmanager Overheid", "Leaseauto en thuiswerken"), config_v2)
    assert filtered.career_track == "commercial_b2b"
    assert filtered.ranking_components["company_car"] == 0.15


def test_excluded_title_terms_match_whole_words(config_v2):
    config_v2.exclude_title_terms = ["crypto"]
    assert apply_filters(job("Business Development Manager (Crypto)", ""), config_v2).filter_reason == "excluded title term: crypto"
    assert apply_filters(job("Implementation Specialist", "customer onboarding"), config_v2).filter_result == "candidate"
