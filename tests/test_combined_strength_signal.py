"""Tests for the combined national/club strength signal (rankings.
blended_national_rating, club_strength.club_legacy_rating/percent_capped)
added alongside the calibration seed-count increase - see README's
calibration section for the real, measured before/after numbers this
produced."""

from rugby_sim.data.sources.club_strength import (
    CLUB_CAPPED_WEIGHT, CLUB_CAPPED_WEIGHT_NO_EUROCUP, CLUB_ELO_WEIGHT,
    CLUB_SQUAD_WEIGHT, CLUB_SQUAD_WEIGHT_NO_EUROCUP, club_legacy_rating, percent_capped,
)
from rugby_sim.models.attributes import Attributes
from rugby_sim.models.player import Player
from rugby_sim.models.position import Position
from rugby_sim.models.team import Lineup, Team
from rugby_sim.tournament.rankings import NATIONAL_RANKING_WEIGHT, NATIONAL_SQUAD_WEIGHT, blended_national_rating


def test_national_weights_sum_to_one():
    assert abs((NATIONAL_RANKING_WEIGHT + NATIONAL_SQUAD_WEIGHT) - 1.0) < 1e-9


def test_blended_national_rating_is_a_true_weighted_average():
    rating = blended_national_rating(ranking_points=90.0, squad_quality=70.0)
    expected = 90.0 * NATIONAL_RANKING_WEIGHT + 70.0 * NATIONAL_SQUAD_WEIGHT
    assert abs(rating - expected) < 1e-9


def test_blended_national_rating_matches_inputs_when_they_agree():
    assert abs(blended_national_rating(80.0, 80.0) - 80.0) < 1e-9


def test_club_weights_with_eurocup_sum_to_one():
    assert abs((CLUB_SQUAD_WEIGHT + CLUB_CAPPED_WEIGHT + CLUB_ELO_WEIGHT) - 1.0) < 1e-9


def test_club_weights_without_eurocup_renormalize_to_one():
    assert abs((CLUB_SQUAD_WEIGHT_NO_EUROCUP + CLUB_CAPPED_WEIGHT_NO_EUROCUP) - 1.0) < 1e-9


def _make_team(name="Test Club", caps_by_name=None):
    caps_by_name = caps_by_name or {}
    lineup = Lineup()
    for i, pos in enumerate(list(Position)[:15]):
        player = Player(name=f"Player {i}", nation=name, natural_position=pos, attributes=Attributes(),
                         caps=caps_by_name.get(f"Player {i}"))
        lineup.set_starter(pos, player)
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_percent_capped_is_zero_with_no_known_capped_names(monkeypatch):
    import rugby_sim.data.sources.club_strength as club_strength
    monkeypatch.setattr(club_strength, "_capped_player_names", lambda: frozenset())
    team = _make_team()
    assert percent_capped(team) == 0.0


def test_percent_capped_counts_name_matches(monkeypatch):
    import rugby_sim.data.sources.club_strength as club_strength
    monkeypatch.setattr(club_strength, "_capped_player_names", lambda: frozenset({"player 0", "player 1", "player 2"}))
    team = _make_team()
    assert abs(percent_capped(team) - (3 / 15 * 100)) < 1e-9


def test_percent_capped_empty_lineup_is_zero():
    team = Team(name="Empty", short_code="EMP", lineup=Lineup())
    assert percent_capped(team) == 0.0


def test_club_legacy_rating_falls_back_when_no_eurocup_data(monkeypatch):
    import rugby_sim.data.sources.club_strength as club_strength
    monkeypatch.setattr(club_strength, "_sport_eden_rating", lambda sport_eden_team, year: None)
    monkeypatch.setattr(club_strength, "percent_capped", lambda team: 20.0)
    team = _make_team()
    team.lineup.squad_quality_score = lambda: 70.0  # type: ignore[method-assign]
    rating = club_legacy_rating("__unknown_code__", team)
    expected = 70.0 * CLUB_SQUAD_WEIGHT_NO_EUROCUP + 20.0 * CLUB_CAPPED_WEIGHT_NO_EUROCUP
    assert abs(rating - expected) < 1e-9
