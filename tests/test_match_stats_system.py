"""Verification for the match stats/analysis system (match-engine-depth
Phase 16): every new stat is credited at the exact point the engine
already resolves that real outcome (no new rolls), and the new DERIVED
percentages (possession/scrum/lineout/kicking/try-conversion/red-zone)
stay internally consistent with their underlying raw counts."""

import pytest

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.results import TeamMatchStats
from rugby_sim.engine.rules.match_rating import ORDINARY
from rugby_sim.match_json import box_score_json
from rugby_sim.models import Attributes, Lineup, Player, Position, Team


def _team(name, attrs=None):
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        player = p if attrs is None else Player(
            p.name, p.nation, p.natural_position,
            Attributes(**{**p.attributes.as_dict(), **attrs}),
        )
        lineup.set_starter(player.natural_position, player)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


def test_new_team_stats_are_non_negative_and_internally_consistent():
    home, away = _team("Home"), _team("Away")
    result = MatchEngine(home, away, seed=7).run()
    for name in (home.name, away.name):
        s = result.stats[name]
        assert s.defenders_beaten >= 0
        assert s.turnovers_conceded >= 0
        assert s.rucks_lost >= 0
        # Of its own scrums and lineouts a side can't win more than all.
        assert 0 <= s.scrums_won <= s.scrums_contested
        assert 0 <= s.lineouts_won <= s.lineouts_contested
        assert s.kicks_attempted >= s.kicks_successful
        assert s.red_zone_possessions >= s.red_zone_tries
        if s.kicks_successful:
            assert s.kicking_metres > 0


def test_defenders_beaten_is_rare_for_an_even_matchup_and_common_for_a_dominant_attack():
    # Statistical check (many seeds) - confirms the threshold is reachable
    # for a genuinely stronger attack, not an unreachable constant (a real
    # bug caught during this feature's own development: the first draft
    # threshold, 8, turned out to NEVER fire under this engine's real edge
    # range, even for a heavily boosted attack).
    dominant_attrs = dict(pace=95, footwork=95, offload=95)

    def total_defenders_beaten(attrs, seeds=30):
        total = 0
        for seed in range(seeds):
            home = _team("Home", attrs)
            away = _team("Away")
            result = MatchEngine(home, away, seed=seed).run()
            total += result.stats["Home"].defenders_beaten
        return total

    assert total_defenders_beaten(dominant_attrs) > total_defenders_beaten(None)


def test_turnovers_conceded_mirrors_the_opponents_turnovers_won():
    home, away = _team("Home"), _team("Away")
    result = MatchEngine(home, away, seed=3).run()
    # Every turnover the engine credits to one team as "won" has a real,
    # matching "conceded" on the other side (breakdown turnover, handling
    # error, scrum-against-the-head, lineout steal, box-kick charge-down
    # all credit both sides together - see each branch's own comment) -
    # confirmed as an exact match, not just "both non-zero".
    assert result.stats["Home"].turnovers_won == result.stats["Away"].turnovers_conceded
    assert result.stats["Away"].turnovers_won == result.stats["Home"].turnovers_conceded


def test_a_good_rating_does_not_need_points():
    result = MatchEngine(_team("Home"), _team("Away"), seed=7).run()
    assert any(ps.rating10 > ORDINARY + 0.5 for ps in result.player_stats if not ps.points)


def test_the_box_score_works_out_shares_and_rates():
    result = MatchEngine(_team("Home"), _team("Away"), seed=7).run()
    stats = box_score_json(result.stats)
    assert stats["Home"]["possession_pct"] + stats["Away"]["possession_pct"] == pytest.approx(100, abs=0.2)
    rates = {
        "scrum_success_rate": ("scrums_won", "scrums_contested"), "lineout_success_rate": ("lineouts_won", "lineouts_contested"),
        "kicking_accuracy": ("kicks_successful", "kicks_attempted"), "try_conversion_rate": ("conversions", "tries"),
        "red_zone_efficiency": ("red_zone_tries", "red_zone_possessions"),
    }
    for team in stats.values():
        for rate, (made, attempted) in rates.items():
            assert team[rate] == (round(100 * team[made] / team[attempted], 1) if team[attempted] else None), rate


def test_a_box_score_before_anything_has_happened():
    stats = box_score_json({"home": TeamMatchStats(), "away": TeamMatchStats()})
    assert stats["home"]["possession_pct"] == stats["away"]["possession_pct"] == 50
    assert stats["home"]["kicking_accuracy"] is None
