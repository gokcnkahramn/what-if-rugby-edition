"""The play between the decisive moments of the Old Engine: as much work as in
a real match, done by the right people, and never a word about the result."""

from collections import Counter
from statistics import mean

import pytest

from rugby_sim.engine import MatchEngine
from rugby_sim.engine.old.routine_play import RoutinePlay
from rugby_sim.models.position import Position

from squads import make_squad

SEEDS = range(24)
# What a side does in a real match, give or take 25 %.
REAL = {
    "tackles_made": 150, "tackles_missed": 21.6, "carries": 118, "metres_gained": 418, "passes": 162,
    "kicks_attempted": 29, "lineouts_contested": 14, "handling_errors": 8.6, "penalties_conceded": 9.6,
}


NO_PLAN = {"attack_shape": "balanced", "defensive_style": "balanced", "kick_tendency": "balanced"}


def play(home=None, seeds=SEEDS, **plan):
    """`plan` is what the manager of Home chose."""
    home, away = home or make_squad("Home", 1), make_squad("Away", 2)
    tactics = {"Home": {**NO_PLAN, **plan}, "Away": NO_PLAN}
    return [MatchEngine(home, away, seed=seed, tactics=tactics).run() for seed in seeds]


@pytest.fixture(scope="module")
def results():
    return play()


@pytest.mark.parametrize("statistic", REAL)
def test_a_side_does_as_much_as_in_a_real_match(results, statistic):
    average = mean(getattr(stats, statistic) for r in results for stats in r.stats.values())
    assert 0.75 < average / REAL[statistic] < 1.25


def test_everybody_does_the_work_of_his_position(results):
    work = {field: Counter() for field in ("tackles_made", "metres_gained", "passes", "kicks")}
    for r in results:
        for ps in r.player_stats:
            for field, by_position in work.items():
                by_position[ps.position] += getattr(ps, field)
    P = Position
    assert work["tackles_made"][P.OPENSIDE_FLANKER] > 2 * work["tackles_made"][P.LEFT_WING]
    assert work["metres_gained"][P.FULLBACK] > 3 * work["metres_gained"][P.LOOSEHEAD_PROP]
    assert work["passes"][P.SCRUM_HALF] > 0.35 * sum(work["passes"].values())
    assert work["kicks"][P.TIGHTHEAD_PROP] < 0.02 * sum(work["kicks"].values())


def test_a_team_does_what_its_players_do(results):
    names = {"kicks": "kicks_attempted", "knock_ons": "handling_errors"}
    for r in results:
        for name, stats in r.stats.items():
            players = [ps for ps in r.player_stats if ps.team == name]
            for field in ("carries", "metres_gained", "defenders_beaten", "tackles_made", "tackles_missed", "passes",
                          "kicks", "knock_ons", "penalties_conceded", "yellow_cards", "red_cards"):
                assert sum(getattr(ps, field) for ps in players) == getattr(stats, names.get(field, field)), field


def test_it_never_decides_anything(monkeypatch, results):
    def decided(result):
        return result.score_home, result.score_away, result.card_details, result.injury_details

    monkeypatch.setattr(RoutinePlay, "_play_between", lambda *args: None)
    monkeypatch.setattr(RoutinePlay, "_build_up", lambda *args: None)
    assert [decided(r) for r in play()] == [decided(r) for r in results]


def test_poor_tacklers_miss_more():
    home = make_squad("Home", 1)
    for slot in home.lineup.starters.values():
        level = 95 if slot.position is Position.OPENSIDE_FLANKER else 40
        slot.player.attributes.tackling = slot.player.attributes.tackle_technique = level
    missed = Counter()
    for ps in (ps for r in play(home=home) for ps in r.player_stats if ps.team == "Home"):
        missed[ps.position] += ps.tackles_missed
    assert missed[Position.OPENSIDE_FLANKER] < 0.6 * missed[Position.BLINDSIDE_FLANKER]


def test_a_side_with_the_ball_in_hand_passes_more_and_kicks_less():
    # From one match to the next the number of kicks differs as much as between the plans.
    runs, kicks = ([r.stats["Home"] for r in play(seeds=range(60), kick_tendency=choice)]
                   for choice in ("ball_in_hand", "kick_heavy"))
    assert mean(s.passes for s in runs) > 1.1 * mean(s.passes for s in kicks)
    assert mean(s.kicks_attempted for s in runs) < 0.92 * mean(s.kicks_attempted for s in kicks)


def test_fifteen_players_share_the_minutes_of_a_match(results):
    whole = [r for r in results if not r.card_details and all(s.substitutions == 8 or not s.injuries for s in r.stats.values())]
    assert whole
    for r in whole:
        for name in r.stats:
            assert sum(ps.minutes for ps in r.player_stats if ps.team == name) == 15 * 80


def test_the_commentary_goes_forward_and_does_not_repeat_itself(results):
    lines = []
    for r in results:
        lines.append(len(r.events))
        minutes = [e.minute for e in r.events]
        assert minutes == sorted(minutes)
        last = ""
        for e in (e for e in r.events if e.kind == "knock_on"):
            words = e.text.replace(e.player, "").replace("Home", "").replace("Away", "")
            assert words != last
            last = words
        assert all(e.kind for e in r.events)
    assert 75 < mean(lines) < 110


def test_the_first_half_ends_at_forty_minutes(results):
    for r in results:
        [half_time] = [i for i, e in enumerate(r.events) if e.kind == "half_time"]
        assert r.events[half_time].minute == 40
        assert all(e.minute > 40 for e in r.events[half_time + 1:])
