"""The "what if" forecast: the same two line-ups play many matches, and the results are
counted, not smoothed or made up."""

from collections import Counter

import pytest

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.engine.rules.replacements import PlannedChange
from rugby_sim.match_sessions import ENGINES
from rugby_sim.models import Lineup, Position, Team
from rugby_sim.tournament import monte_carlo
from rugby_sim.tournament.monte_carlo import MOST_RUNS, Fixture, in_percent, play_many

RUNS = 60


def _team(name: str) -> Team:
    lineup = Lineup()
    for player in ENGLAND_SAMPLE:
        lineup.set_starter(player.natural_position, player)
    lineup.captain = lineup.starters[Position.FLY_HALF].player
    return Team(name=name, short_code=name[:3].upper(), lineup=lineup)


@pytest.fixture(scope="module")
def results():
    return play_many(Fixture(_team("Home"), _team("Away")), RUNS)


def test_every_match_is_another_one(results):
    assert len(results) == RUNS and len({(one.score_home, one.score_away) for one in results}) > RUNS / 2


@pytest.mark.parametrize("engine", ENGINES)
def test_there_is_a_limit_to_how_many(engine, monkeypatch):
    class Counts:
        def map(self, play, tasks):
            return [seed for _, seed in tasks]

    monkeypatch.setattr(monte_carlo, "_executor", Counts)
    assert play_many(Fixture(_team("Home"), _team("Away"), engine), 5000) == list(range(MOST_RUNS[engine]))


@pytest.mark.parametrize("engine, plays", [("old", "MatchEngine"), ("spatial", "SpatialSimulation")])
def test_the_right_engine_hears_everything_about_the_match(engine, plays, monkeypatch):
    told = {}

    class Engine:
        def __init__(self, home, away, **everything):
            told.update(everything)
            self.personnel = self

        def plan_changes(self, team, changes):
            told["plan"] = (getattr(team, "name", team).lower(), changes)

        plan = plan_changes
        start = run = play_to_the_end = lambda self: None

    monkeypatch.setattr(monte_carlo, plays, Engine)
    monkeypatch.setattr(monte_carlo, "spatial_result_to_match_result", lambda sim: None)
    plan, changes, tired = {"defensive_style": "blitz"}, [PlannedChange(0, Position.HOOKER, 50)], ENGLAND_SAMPLE[4]
    monte_carlo._play((Fixture(_team("Home"), _team("Away"), engine, {"away": plan}, home_advantage_for="Away",
                               condition={tired.key: 71.0}, plans={"away": changes}), 7))
    assert (told["seed"], told["home_advantage_for"]) == (7, "Away")
    assert plan == (told["away_tactics"] if engine == "spatial" else told["tactics"]["Away"])
    assert told["plan"] == ("away", changes) and told["initial_condition"] == {id(tired): 71.0}


def test_the_winners_are_counted(results):
    outcome = in_percent(results, "Home", "Away")["outcome_pct"]
    assert outcome["home_win"] == round(100 * sum(one.score_home > one.score_away for one in results) / RUNS, 1)
    assert sum(outcome.values()) == pytest.approx(100, abs=0.2)


def test_the_best_players_are_counted_and_nobody_else_is_named(results):
    best = in_percent(results, "Home", "Away")["player_of_the_match_distribution"]
    counted = Counter(one.player_of_the_match.name for one in results)
    assert {one["name"]: one["pct"] for one in best} == {name: round(100 * count / RUNS, 1) for name, count in counted.items()}
    assert [one["pct"] for one in best] == sorted((one["pct"] for one in best), reverse=True)


def test_every_number_of_a_team_has_its_distribution(results):
    numbers = in_percent(results, "Home", "Away")["team_stats_distribution"]["Home"]
    assert numbers.keys() >= {"tries", "possessions", "territory_pct", "carries", "scrums_won"}
    for name, distribution in numbers.items():
        assert sum(one["pct"] for one in distribution) == pytest.approx(100, abs=0.6), name


def test_few_different_numbers_stand_for_themselves_and_many_are_put_together():
    in_words = lambda values: [one["label"] for one in monte_carlo._how_often(values)]  # noqa: E731
    assert in_words([3, 0, 0, 2]) == ["0", "2", "3"]
    assert in_words(range(3, 54)) == ["3–11", "12–20", "21–29", "30–38", "39–47", "48–56"]
    assert in_words([40 + step / 2 for step in range(25)]) == ["40–42", "42–44", "44–46", "46–48", "48–50", "50–52"]
    assert in_words(range(11)) == ["0–1", "2–3", "4–5", "6–7", "8–9", "10–11"]
