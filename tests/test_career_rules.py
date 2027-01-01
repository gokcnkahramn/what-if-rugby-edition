"""What goes on from one season to the next: money, contracts, ageing, the board, and who goes
up and down."""

import random

import pytest

from rugby_sim.career import ageing
from rugby_sim.career.board import Goal, goal_for, verdict
from rugby_sim.career.contracts import LONGEST, Talks, begin_talks, longer, says_yes, years_bound
from rugby_sim.career.history import how_it_ended
from rugby_sim.career.money import SALARY_CAP, buy_out_fee, cap_room, pay, severance, transfer_budget, wage_bill, worth
from rugby_sim.career.quotas import foreign_limit, has_room_for, is_foreign
from rugby_sim.career.up_and_down import places_next_year
from rugby_sim.data.birth_dates import only_country
from rugby_sim.models.position import Position
from rugby_sim.tournament.fixtures import Fixture
from rugby_sim.tournament.report import BracketRound, TournamentReport
from rugby_sim.tournament.season_plan import SeasonFixtureBlock, clubs_of, league_in
from rugby_sim.tournament.standings import Standings
from tests.small_season import make_pool
from tests.squads import empty_result, make_player


def _player(level: float = 66, name: str = "Somebody"):
    return make_player(name, Position.FLY_HALF, random.Random(name), level)


# -- money ------------------------------------------------------------------------------------

def test_a_better_player_earns_more_and_a_richer_league_pays_more():
    good, better = _player(60), _player(80)
    assert worth(better, "premiership") > worth(good, "premiership")
    assert worth(good, "premiership") > worth(good, "pro_d2")


@pytest.mark.parametrize("league", SALARY_CAP)
@pytest.mark.parametrize("level", [50, 90])
def test_a_club_pays_its_squad_within_the_cap(league, level):
    squad = make_pool("Club") if level == 50 else [_player(level, f"Star {i}") for i in range(40)]
    pay(squad, league)
    assert 0 < wage_bill(squad, league) <= SALARY_CAP[league]


def test_one_player_of_a_premiership_club_costs_nothing_of_the_cap():
    squad = make_pool("Club")
    pay(squad, "premiership")
    before = cap_room(squad, "premiership")
    squad[0].is_marquee = True
    assert cap_room(squad, "premiership") == before + squad[0].salary
    assert cap_room(squad, "top14") == SALARY_CAP["top14"] - sum(player.salary for player in squad)


def test_what_it_costs_to_end_a_contract():
    player = _player()
    player.salary, player.contract_years_left = 100_000, 3
    assert (buy_out_fee(player), severance(player)) == (300_000, 150_000)
    player.contract_years_left = 0
    assert (buy_out_fee(player), severance(player)) == (0, 0)


def test_a_board_that_trusts_its_manager_gives_him_more_and_half_of_what_was_left():
    assert transfer_budget("urc", 90) > transfer_budget("urc", 30) > 0
    assert transfer_budget("urc", 50, left=100_000) == transfer_budget("urc", 50) + 50_000


# -- contracts ------------------------------------------------------------------------------------

def test_every_contract_gets_shorter_by_a_year_or_is_a_new_one():
    for player in make_pool("Club"):
        years = [years_bound(player, year) for year in range(2022, 2031)]
        assert all(0 <= one <= LONGEST for one in years)
        assert all(after >= before - 1 for before, after in zip(years, years[1:]))
        assert min(years[i] for i in range(len(years))) <= 1


def test_he_takes_what_he_has_asked_for():
    for number in range(50):
        player = _player(60 + number % 20, f"Man {number}")
        talks = begin_talks(player, "premiership", 2025)
        assert talks.least <= talks.asks
        for years in range(1, LONGEST + 1):
            assert says_yes(Talks(talks.asks, talks.least), longer(talks.asks, years, player, 2025), years, player, 2025) is None


def test_he_comes_down_with_every_offer_until_he_has_had_enough():
    player = _player()
    talks = begin_talks(player, "premiership", 2025)
    first, offer = talks.asks, int(talks.least * 0.9)
    second = says_yes(talks, offer, 1, player, 2025)
    assert talks.least <= second <= first and not talks.are_over
    assert says_yes(Talks(second, talks.least), second, 1, player, 2025) is None
    says_yes(talks, offer, 1, player, 2025)
    says_yes(talks, offer, 1, player, 2025)
    assert talks.are_over


def test_an_offer_that_is_an_insult_costs_more_patience():
    player = _player()
    talks = begin_talks(player, "premiership", 2025)
    says_yes(talks, int(talks.least * 0.3), 1, player, 2025)
    assert talks.patience == begin_talks(player, "premiership", 2025).patience - 2


def test_somebody_of_a_better_club_wants_more():
    player = _player()
    assert begin_talks(player, "urc", 2025, steps_down=5).least > begin_talks(player, "urc", 2025).least


# -- growing older ----------------------------------------------------------------------------------

def _aged(monkeypatch, age: int) -> None:
    monkeypatch.setattr(ageing, "age_on", lambda player, day: age + int(day[:4]) - 2026)


def _change(monkeypatch, age: int, years: int = 1) -> float:
    """Of the rating, on average over many players who haven't stopped."""
    _aged(monkeypatch, age)
    before = [_player(66, f"Man {i}") for i in range(300)]
    after = [ageing.grown_older(player, 2026, 2026 + years) for player in before]
    return sum(now.best_rating - was.best_rating for was, now in zip(before, after) if now) / sum(now is not None for now in after)


def test_the_young_get_better_and_the_old_get_worse(monkeypatch):
    assert _change(monkeypatch, 19) > 0.5
    assert _change(monkeypatch, 36) < -0.5


@pytest.mark.parametrize("points", [-2, -0.4, -0.15, 0, 0.4, 1])
def test_small_changes_add_up(points):
    """Abilities are whole numbers."""
    players = [_player(66, f"Man {i}") for i in range(300)]
    changes = [ageing.replace(player, attributes=ageing._changed(player, points)).best_rating - player.best_rating for player in players]
    assert sum(changes) / len(changes) == pytest.approx(points, abs=0.1)


def test_only_the_old_stop_and_nobody_changes_twice_in_another_way(monkeypatch):
    players = [_player(66, f"Man {i}") for i in range(200)]
    _aged(monkeypatch, 25)
    assert all(ageing.grown_older(player, 2026, 2028) for player in players)
    _aged(monkeypatch, 35)
    first, again = ([ageing.grown_older(player, 2026, 2028) for player in players] for _ in range(2))
    assert 0 < first.count(None) < len(players)
    assert first == again


def test_somebody_whose_age_nobody_knows_stays_as_he_is(monkeypatch):
    monkeypatch.setattr(ageing, "age_on", lambda player, day: None)
    player = _player()
    assert ageing.grown_older(player, 2026, 2030).best_rating == player.best_rating


# -- foreign players ------------------------------------------------------------------------------------

def test_a_club_over_the_limit_may_replace_its_foreigners_but_not_add_to_them():
    squad = make_pool("Munster")[:20]
    for player in squad[:5]:
        player.real_nation = "RSA"
    new = _player()
    new.real_nation = "RSA"
    assert foreign_limit("MUN", had=5) == 5 and foreign_limit("MUN") == 3
    assert not has_room_for(new, squad, "MUN", had=5)
    assert has_room_for(new, squad[1:], "MUN", had=5)
    new.real_nation = None  # nobody knows
    assert has_room_for(new, squad, "MUN", had=5)
    assert foreign_limit("BAT") is None and foreign_limit("DRU") is None


def test_somebody_whose_country_is_not_known_is_at_home_where_he_really_plays():
    player = _player()
    assert not is_foreign(player, "TLS")
    player.club_country = "SCO"
    assert is_foreign(player, "TLS") and not is_foreign(player, "EDI")
    player.real_nation = "FRA"  # known after all
    assert is_foreign(player, "EDI") and not is_foreign(player, "TLS")


def test_whom_somebody_plays_for_matters_more_than_where_he_was_born():
    assert only_country("James Lowe") == "IRE"  # from New Zealand
    assert only_country("Jamie Ritchie") == "SCO"  # Wikidata only has the United Kingdom
    assert only_country("Nobody Of That Name") is None


# -- the board ---------------------------------------------------------------------------------------------

TEAMS = [f"Team {i}" for i in range(1, 11)]


def _league_goal(rank: int) -> Goal:
    strengths = {team: 100 - i for i, team in enumerate(TEAMS)}
    block = SeasonFixtureBlock("real_club", "premiership", "Premiership Rugby 2025–26", TEAMS, [])
    return goal_for([block], TEAMS[rank - 1], strengths, play_offs=4)


def _table(*order: str) -> TournamentReport:
    table = Standings(list(order))
    for place, team in enumerate(order):
        table.rows[team].won = len(order) - place
    return TournamentReport("League", standings=table)


@pytest.mark.parametrize("rank, words", [
    (1, "Win the Premiership"), (3, "Reach the play-offs of the Premiership"),
    (6, "Finish 7th or better in the Premiership"), (10, "Finish 9th or better in the Premiership"),
])
def test_the_board_wants_what_the_squad_is_good_for(rank, words):
    assert _league_goal(rank).words == words


@pytest.mark.parametrize("place, reached", [(1, True), (7, True), (8, False), (10, False)])
def test_the_board_looks_at_the_table(place, reached):
    goal, order = _league_goal(6), [team for team in TEAMS if team != "Team 6"]
    order.insert(place - 1, "Team 6")
    judged = verdict(goal, {"premiership": _table(*order)}, "Team 6")
    assert judged.reached == reached and (judged.change > 0) == reached


def test_a_second_title_pleases_the_board_as_well():
    goal = _league_goal(6)
    league, cup = _table("Team 1", "Team 6", *TEAMS[1:5], *TEAMS[6:]), TournamentReport("Cup", champion="Team 6")
    without, with_it = (verdict(goal, {"premiership": league, "cup": one}, "Team 6").change for one in (None, cup))
    assert with_it == without + 10


def test_a_world_cup_comes_first_and_is_measured_by_rounds():
    blocks = [SeasonFixtureBlock("real", "six_nations", "Six Nations 2027", TEAMS[:6], []),
              SeasonFixtureBlock("world_cup_2027", "2027", "Rugby World Cup 2027", TEAMS)]
    goal = goal_for(blocks, "Team 3", {team: 100 - i for i, team in enumerate(TEAMS)})
    assert goal.words == "Reach the semi-finals of the Rugby World Cup"
    semi = [BracketRound("semi-final", [Fixture("Team 3", "Team 1", 1, "semi-final"), Fixture("Team 2", "Team 4", 1, "semi-final")])]
    quarter = [BracketRound("quarter-final", [Fixture("Team 3", "Team 1", 1, "quarter-final")] + [Fixture("a", "b", 1)] * 3)]
    assert verdict(goal, {"2027": TournamentReport("Cup", bracket=semi)}, "Team 3").reached
    assert not verdict(goal, {"2027": TournamentReport("Cup", bracket=quarter)}, "Team 3").reached


def test_how_a_season_is_remembered():
    report = _table("Team 2", "Team 1", "Team 3")
    report.bracket = [BracketRound("Semi-final", [Fixture("Team 1", "Team 4", 1, "Semi-final")]),
                      BracketRound("Final", [Fixture("Team 2", "Team 1", 1, "Final")])]
    report.champion = "Team 2"
    assert how_it_ended("Team 1", report) == "2nd, lost the final"
    assert how_it_ended("Team 2", report) == "1st, champions"
    assert how_it_ended("Team 3", report) == "3rd"
    tests = TournamentReport("Tests", results=[empty_result("Team 1", "Team 2", score_home=10), empty_result("Team 3", "Team 1", score_home=3)])
    assert how_it_ended("Team 1", tests, can_be_won=False) == "1 of 2 won"


# -- up and down ------------------------------------------------------------------------------------------------

def _table_with(league: str, year: int, first: str = None, last: str = None) -> list:
    middle = [club for club in clubs_of(league, year) if club not in (first, last)]
    return [*([first] if first else []), *middle, *([last] if last else [])]


def _next_year(league, year, table, champion=None, me="Nobody", levels=None) -> dict:
    return places_next_year(league, year, table, champion, me, {}, levels or {})


def test_the_last_of_my_top_14_goes_down_instead_of_the_one_that_really_did():
    places = _next_year("top14", 2025, _table_with("top14", 2025, last="Castres Olympique"))
    assert league_in("Castres Olympique", 2026, places) == "pro_d2"
    assert league_in("US Montauban", 2026, places) == "top14"  # really went down
    assert league_in("Vannes", 2026, places) == "top14"  # really came up
    for league in ("top14", "pro_d2"):
        assert len(clubs_of(league, 2026, places)) == len(clubs_of(league, 2026))
    assert not set(clubs_of("top14", 2026, places)) & set(clubs_of("pro_d2", 2026, places))


def test_who_ends_as_he_really_did_changes_nothing():
    assert _next_year("top14", 2025, _table_with("top14", 2025, last="US Montauban")) == {}
    assert _next_year("pro_d2", 2025, _table_with("pro_d2", 2025), champion="Vannes") == {}


def test_the_champion_of_my_pro_d2_comes_up():
    places = _next_year("pro_d2", 2025, _table_with("pro_d2", 2025), champion="SU Agen")
    assert league_in("SU Agen", 2026, places) == "top14" and league_in("Vannes", 2026, places) == "pro_d2"


def test_after_the_last_year_of_the_data_the_strongest_comes_up_and_the_weakest_goes_down():
    levels = {"Brive": 80, "Stade Francais": 50}
    levels.update({club: 70 for club in clubs_of("top14", 2027) if club not in levels})
    up = _next_year("top14", 2026, _table_with("top14", 2026, last="RC Toulon"), levels=levels)
    assert (league_in("RC Toulon", 2027, up), league_in("Brive", 2027, up)) == ("pro_d2", "top14")
    down = _next_year("pro_d2", 2026, _table_with("pro_d2", 2026), champion="SU Agen", levels=levels)
    assert (league_in("SU Agen", 2027, down), league_in("Stade Francais", 2027, down)) == ("top14", "pro_d2")


def test_my_club_stays_if_nobody_knows_the_matches_of_the_second_league():
    """Brive really went down in 2023, and there is no Pro D2 of that year in the data."""
    assert league_in("Brive", 2023) is None
    places = _next_year("top14", 2022, _table_with("top14", 2022, last="Brive"), me="Brive")
    assert league_in("Brive", 2023, places) == "top14"


def test_no_other_league_has_one_below_it():
    assert _next_year("premiership", 2025, _table_with("premiership", 2025)) == {}
