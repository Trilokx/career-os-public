from src.sources.ats_scrapers_source import EXCLUDED_PROVIDERS, NUTS3_TOWN, dutch_location


def test_eures_regions_become_towns_the_commute_check_understands():
    assert dutch_location('NL (NL33C)') == 'Rotterdam, Nederland'
    assert dutch_location('NL (NL332)') == 'Den Haag, Nederland'
    assert dutch_location('NL') == 'Nederland'
    assert dutch_location('NL (NL999)') == 'Nederland'
    assert dutch_location('Amsterdam, Netherlands') == 'Amsterdam, Netherlands'
    assert dutch_location(None) is None


def test_every_dutch_nuts3_region_has_a_town_and_dutch_sources_are_read():
    assert len({code for code in NUTS3_TOWN if code.startswith('NL')}) >= 40
    assert {'eures', 'workday', 'recruitee', 'personio'}.isdisjoint(EXCLUDED_PROVIDERS)
