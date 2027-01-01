"""One season after the other: what goes on, what begins anew, and when it is over."""

from types import SimpleNamespace

import pytest

from rugby_sim.api_season import SEASONS_OPEN
from rugby_sim.career import seasons
from rugby_sim.career.seasons import first_season, look_back, next_season, why_it_ends
from rugby_sim.career.whereabouts import STOPPED
from rugby_sim.open_games import close_all
from rugby_sim.saves import list_saves, read_match
from rugby_sim.tournament.report import TournamentReport
from rugby_sim.tournament.season_plan import LAST_YEAR
from rugby_sim.tournament.standings import Standings
from tests.app_client import get, play_my_fixture, play_through, post
from tests.small_season import CLUBS, MY_CLUB, MY_TEAM, small_world


@pytest.fixture
def _four_clubs(monkeypatch):
    small_world(monkeypatch)


def _over(session, order=None):
    """As if it had been played. `order`: of my league, the best first."""
    for block in session.blocks:
        teams = order if order and my_league(session) is block else sorted(block.team_names)
        table = Standings(teams)
        for place, team in enumerate(teams):
            table.rows[team].won = len(teams) - place
        report = TournamentReport(block.display_name, standings=table)
        session.parts.append(SimpleNamespace(block=block, report=report, results=[], winner=report.winner))
    return session


def my_league(session):
    return session.blocks[0]


# -- one after the other, really played ------------------------------------------------------------

def _play_a_season(state: dict, closed_in_between: bool = False) -> dict:
    state = post(f"/api/season/{state['id']}/start")
    if closed_in_between:
        state = play_my_fixture("season", state)
        close_all()
        state = get(f"/api/season/{state['id']}")
    return play_through("season", state)[-1]


@pytest.mark.usefixtures("_four_clubs")
def test_two_seasons_with_the_program_closed_in_between():
    first = post("/api/season/open", kind="club", code=MY_CLUB, year=2025, seed=3, engine="spatial")
    years = {player["name"]: SEASONS_OPEN.games[first["id"]].squad[i].contract_years_left
             for i, player in enumerate(get(f"/api/season/{first['id']}/market")["squad"])}
    end = _play_a_season(first)
    assert end["career"]["end"]["over"] is None and end["career"]["past"] == []
    last_match = list_saves("season")[0]["results"]

    summer = post(f"/api/season/{first['id']}/next")
    assert (summer["id"], summer["status"], summer["year"]) == (first["id"], "summer", 2026)
    assert [(save["title"], save["results"], save["match"]) for save in list_saves("season")] == [(f"{MY_TEAM} 2026", 0, None)]
    assert all(read_match(first["id"], results) is None for results in range(last_match + 1))
    assert summer["career"]["past"] == [{key: value for key, value in end["career"]["end"].items() if key != "over"}]
    assert summer["board"]["confidence"] == end["career"]["end"]["confidence"]

    close_all()
    again = get(f"/api/season/{first['id']}")
    assert (again["status"], again["year"], again["inbox"]) == ("summer", 2026, summer["inbox"])
    market = get(f"/api/season/{first['id']}/market")
    assert {player["name"]: player["years"] for player in market["squad"]} == {name: number - 1 for name, number in years.items()}
    renewed = [player for player in market["squad"] if not player["years"]][:20]
    for player in renewed:
        post(f"/api/season/{first['id']}/market/offer", key=player["key"], salary=player["asks"], years=1)

    end = _play_a_season(summer, closed_in_between=True)
    assert (end["status"], end["year"], len(end["now"]["results"])) == ("finished", 2026, 6)
    assert SEASONS_OPEN.games[first["id"]].engine == "spatial"
    assert {player["name"] for player in renewed} <= {player["name"] for player in end["squad"]}
    assert all(years[player["name"]] > 1 or player["name"] in {one["name"] for one in renewed} for player in end["squad"])
    assert [season["year"] for season in post(f"/api/season/{first['id']}/next")["career"]["past"]] == [2025, 2026]


@pytest.mark.usefixtures("_four_clubs")
def test_there_is_no_next_season_before_this_one_is_over():
    state = post("/api/season/open", kind="club", code=MY_CLUB, year=2025)
    assert "isn't over yet" in post(f"/api/season/{state['id']}/next", status=400)["error"]


# -- what goes on ---------------------------------------------------------------------------------------

@pytest.mark.usefixtures("_four_clubs")
def test_a_club_goes_on_with_its_players_and_its_team():
    old = first_season(MY_CLUB, "club", 2025, seed=1)
    old.career.moved["somebody"] = CLUBS[1]
    old.tactics, old.engine = {"attack_shape": "wide"}, "spatial"
    new = next_season(_over(old, CLUBS))
    assert [player.key for player in new.squad] == [player.key for player in old.squad]
    assert [player.salary for player in new.squad] == [player.salary for player in old.squad]
    assert (new.sheet, new.tactics, new.engine) == (old.sheet, old.tactics, "spatial")
    assert new.career.moved == old.career.moved and new.career.moved is not old.career.moved
    assert new.transfer_log == [] and new.all_results == [] and new.market.window.kind == "summer"


@pytest.mark.usefixtures("_four_clubs")
def test_who_has_stopped_is_gone_for_good(monkeypatch):
    old = first_season(MY_CLUB, "club", 2026, seed=1)
    who = old.squad[0]
    monkeypatch.setattr(seasons, "grown_older", lambda player, was_in, year: None if player.key == who.key else player)
    new = next_season(_over(old))
    assert who.key not in [player.key for player in new.squad] and new.career.moved[who.key] == STOPPED
    assert who.key not in [player.key for player in new.market.targets()]
    assert new.career.news[0].title == f"{who.name} has retired"


@pytest.mark.usefixtures("_four_clubs")
def test_a_good_season_is_worth_more_money_than_a_bad_one():
    def budget(order):
        old = first_season(MY_CLUB, "club", 2025, seed=1)
        old.career.goal = old.career.goal._replace(kind="place", number=2)
        return next_season(_over(old, order)).career
    good, bad = budget(CLUBS), budget(CLUBS[::-1])
    assert good.confidence > 60 > bad.confidence and good.budget > bad.budget


def test_a_country_goes_on_with_older_players_and_the_ranking_it_has_earned():
    old = first_season("SCO", "nation", 2026)
    old.rankings.ratings["Scotland"] = 99.0
    new = next_season(_over(old))
    assert (new.year, new.career.goal is not None, len(new.squad) >= 30) == (2027, True, True)
    assert new.rankings.first_rating("Scotland") == new.rankings.rating("Scotland") == 99.0
    assert {player.key for player in new.squad} & {player.key for player in old.squad}
    assert any("World Cup" in block.display_name for block in new.blocks)


def test_a_squad_i_have_picked_myself_stays_together():
    old = first_season("SCO", "nation", 2026)
    old.squad = old.squad[:25]
    new = next_season(_over(old))
    assert {player.key for player in new.squad} <= {player.key for player in old.squad} and len(new.squad) >= 20


# -- up and down --------------------------------------------------------------------------------------------

def test_the_club_goes_down_with_everything_that_follows_from_it():
    old = first_season("CAS", "club", 2025)
    others = [club for club in my_league(old).team_names if club != old.my_team]
    new = next_season(_over(old, [*others, old.my_team]))
    assert [block.key for block in new.blocks] == ["pro_d2"]
    assert new.market.league == "pro_d2" and new.market.cap < old.market.cap
    assert f"{old.my_team} goes down to the Pro D2" in [item.title for item in new.career.news]
    assert f"Vannes goes up to the Top 14" in [item.title for item in new.career.news]


# -- the end -----------------------------------------------------------------------------------------------------

@pytest.mark.usefixtures("_four_clubs")
def test_when_a_career_is_over(monkeypatch):
    old = _over(first_season(MY_CLUB, "club", 2025, seed=1))
    assert why_it_ends(old, look_back(old)) is None
    old.career.confidence = 0
    old.career.goal = old.career.goal._replace(kind="place", number=1)
    for row in old.parts[0].report.standings.rows.values():
        row.won = 0 if row.team == MY_TEAM else 9
    assert "lost its faith" in why_it_ends(old, look_back(old))
    with pytest.raises(ValueError, match="lost its faith"):
        next_season(old)
    old.career.confidence, old.year = 100, LAST_YEAR
    assert f"{LAST_YEAR} is the last season" in why_it_ends(old, look_back(old))
