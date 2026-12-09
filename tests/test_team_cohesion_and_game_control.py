"""Verification for two follow-ups to the match-engine-depth arc:

1. Team legacy/cohesion (`MatchEngine.team_legacy_rating`/`_team_legacy_edge`):
   a historically successful team (real World-Rugby-style ranking rating,
   same real number already tracked for the "Team form" report) plays a
   bit more like a cohesive unit - opt-in, off by default, never applied
   to a Friendly/Draft/custom match with no real ranking context.
2. Real "game control" signal: `TeamMatchStats.passes` (a genuine byproduct
   of the phase loop, scaled by each team's own real attack-shape
   tendency) and `MatchResult.defensive_zone_interventions` (WHERE a
   team's real defensive wins - breakdown turnover, scrum against the
   head, lineout steal - actually happened, by zone)."""

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.match_engine import TEAM_LEGACY_BASELINE, ZONE_TRY_MULTIPLIER
from rugby_sim.models import Attributes, Lineup, Player, Position, Team


def _team(name, attrs=None, positions=None):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        player = p
        if attrs and (positions is None or p.natural_position in positions):
            player = Player(p.name, p.nation, p.natural_position, Attributes(**{**p.attributes.as_dict(), **attrs}))
        lineup.set_starter(player.natural_position, player)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_team_legacy_rating_none_or_neutral_is_a_true_no_op():
    # No `team_legacy_rating` at all (every Friendly/Draft/custom match)
    # must behave EXACTLY like a run from before this feature existed -
    # same for a rating exactly at `TEAM_LEGACY_BASELINE` (bonus clamps to
    # 0.0, no extra RNG consumed either way), so both should reproduce the
    # identical scoreline for the same seed.
    for seed in range(5):
        home_a, away_a = _team("Home"), _team("Away")
        result_a = MatchEngine(home_a, away_a, seed=seed).run()

        home_b, away_b = _team("Home"), _team("Away")
        result_b = MatchEngine(
            home_b, away_b, seed=seed,
            team_legacy_rating={"Home": TEAM_LEGACY_BASELINE, "Away": TEAM_LEGACY_BASELINE},
        ).run()

        assert result_a.score_home == result_b.score_home
        assert result_a.score_away == result_b.score_away


def test_a_historically_successful_team_scores_more_over_many_seeds():
    home_scores, away_scores = 0, 0
    for seed in range(120):
        home, away = _team("Home"), _team("Away")
        result = MatchEngine(
            home, away, seed=seed,
            team_legacy_rating={"Home": 92.5, "Away": 56.0},
        ).run()
        home_scores += result.score_home
        away_scores += result.score_away
    assert home_scores > away_scores


def test_passes_is_a_real_nonzero_byproduct_and_backs_heavy_teams_pass_more():
    plain_passes = 0
    backs_heavy_passes = 0
    backs_positions = {Position.FLY_HALF, Position.INSIDE_CENTRE, Position.OUTSIDE_CENTRE, Position.LEFT_WING, Position.RIGHT_WING, Position.FULLBACK}
    for seed in range(60):
        plain = _team("Plain")
        boosted = _team("Boosted", dict(handling=95, offload=95, passing=95, footwork=90), backs_positions)
        opponent1 = _team("Opp1")
        opponent2 = _team("Opp2")
        plain_passes += MatchEngine(plain, opponent1, seed=seed).run().stats["Plain"].passes
        backs_heavy_passes += MatchEngine(boosted, opponent2, seed=seed).run().stats["Boosted"].passes
    assert plain_passes > 0
    assert backs_heavy_passes > plain_passes


def test_defensive_zone_interventions_are_keyed_by_a_real_zone_and_a_real_team():
    seen_any = False
    for seed in range(40):
        home, away = _team("Home"), _team("Away")
        result = MatchEngine(home, away, seed=seed).run()
        for team_name, zones in result.defensive_zone_interventions.items():
            assert team_name in ("Home", "Away")
            for zone_rel, count in zones.items():
                assert zone_rel in ZONE_TRY_MULTIPLIER
                assert count >= 1
                seen_any = True
    assert seen_any
