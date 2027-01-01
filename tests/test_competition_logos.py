"""Verification for `rugby_sim.data.sources.competition_logos` - real
tournament/competition logo scraping, same pipeline as `team_logos.py`
(see `tests/test_team_logos.py`'s own equivalent coverage)."""

from unittest.mock import patch

from rugby_sim.data.sources import competition_logos


def test_extract_logo_filename_parses_a_real_logo_field():
    fake_wikitext = "{{Infobox rugby league football competition\n| logo = Some Competition logo.jpg\n}}"
    with patch.object(competition_logos, "fetch_wikitext", return_value=fake_wikitext):
        assert competition_logos._extract_logo_filename("six_nations") == "Some Competition logo.jpg"


def test_extract_logo_filename_returns_none_for_an_unknown_code():
    assert competition_logos._extract_logo_filename("not_a_real_competition") is None


def test_extract_logo_filename_returns_none_when_the_field_is_empty():
    fake_wikitext = "{{Infobox rugby union competition\n| logo = \n| alt =\n}}"
    with patch.object(competition_logos, "fetch_wikitext", return_value=fake_wikitext):
        assert competition_logos._extract_logo_filename("six_nations") is None


def test_competition_logo_pages_cover_every_real_round_robin_competition_except_the_two_with_no_usable_logo():
    from rugby_sim.tournament.named_tournaments import list_tournaments

    # `international_test_matches` DOES have a usable logo - it's one of
    # the 3 `HAND_SOURCED_LOGO_CODES` (hand-placed since the catch-all
    # bucket has no real Wikipedia competition article of its own to
    # auto-fetch a `logo =` field from - see that constant's own module
    # docstring), not one of the 2 genuinely-missing-everywhere cases.
    covered_or_known_missing = (
        set(competition_logos.COMPETITION_LOGO_PAGES)
        | set(competition_logos.HAND_SOURCED_LOGO_CODES)
        | {"autumn_nations_series", "rugby_europe_championship"}
    )
    assert set(list_tournaments()) <= covered_or_known_missing


def test_competition_logo_pages_cover_every_professional_era_rwc_edition_for_classic_matches():
    from rugby_sim.data.sources.historical_rwc import AVAILABLE_RWC_YEARS

    for year in AVAILABLE_RWC_YEARS:
        assert f"rwc_{year}" in competition_logos.COMPETITION_LOGO_PAGES
