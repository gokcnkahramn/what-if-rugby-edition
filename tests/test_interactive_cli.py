"""The game in a terminal, with the answers typed in beforehand. A country's players are made
up, so these tests need no data."""

import re

import pytest

from rugby_sim.interactive_cli import __main__ as cli
from rugby_sim.interactive_cli import squads
from tests.squads import make_squad

# The numbers of the answers in the menus.
SINGLE_MATCH, REAL, CUSTOM = "1", "2", "3"
ONE_COUNTRY, ANY_PLAYERS, FROM_A_FILE = "1", "2", "3"
THE_BEST, MY_CHOICE = "1", "2"
ONE_FIFTEEN, A_NEW_FIFTEEN = "1", "2"
ENTER = ""


def _of(name: str, seed: int):
    return lambda season: make_squad(f"{name} {season}", seed).lineup.matchday_squad()


@pytest.fixture
def play(monkeypatch, capsys):
    """Runs the program with these answers, all of which it has to ask for, and gives back
    what it has printed."""
    monkeypatch.setattr(squads, "POOLS", {"ENG": _of("English", 1), "IRE": _of("Irish", 2)})

    def run(*answers: str) -> str:
        waiting = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _question: next(waiting))
        cli.main()
        assert list(waiting) == []
        return capsys.readouterr().out

    return run


def _country(code: str, *then: str) -> tuple:
    return (ONE_COUNTRY, code, ENTER, ENTER, THE_BEST, *then)


def _table(printed: str) -> dict:
    """{team: matches played}, out of the table of the tournament."""
    return {name.strip(): int(played) for name, played in re.findall(r"^(\w.*?) +(\d+) +\d+ +\d+ +\d+ +\d+ +\d+ +-?\d+ +\d+$", printed, re.M)}


def test_a_match_with_a_replacement(play):
    printed = play(
        SINGLE_MATCH, *_country("ENG", "n"), *_country("ire", "n"),
        "y", "7",  # with stops, and the seed
        "y", "1", "9", "6", "n", "n", "n", "n",  # the scrum-half at the first stop, for the one on the bench
    )
    assert "English 2026 21 Scrum-half is on." in printed
    assert re.search(r"^England: .*[1-8] subs$", printed, re.M) and re.search(r"^Ireland: ", printed, re.M)


def test_the_same_country_twice(play):
    printed = play(SINGLE_MATCH, *_country("ENG", "n"), *_country("ENG", "n"), "n", "7")
    assert "England II: " in printed


def test_a_team_of_any_players_picked_by_hand(play, tmp_path):
    file = str(tmp_path / "mine.json")
    by_name = ("9", "irish 1999 hooker", "1")  # instead of one of the eight best
    printed = play(
        SINGLE_MATCH,
        ANY_PLAYERS, "XXX", "ENG", "2003", "IRE", "1999", ENTER, "Mixed", MY_CHOICE,
        "1", *by_name, *["1"] * 13, "2", "y", file,
        FROM_A_FILE, "nowhere.json", file,
        "n", "7",
    )
    assert "There is nothing called 'XXX'." in printed and "46 players to choose from" in printed
    assert "That didn't work" in printed and "Mixed II: " in printed
    lineup = squads.load_team(file).lineup
    assert [slot.player.name for slot in lineup.starters.values()][1] == lineup.captain.name == "Irish 1999 Hooker"
    assert len(lineup.bench) == 8  # nobody was asked about them


def test_a_tournament_of_your_own(play):
    printed = play(
        CUSTOM, "3", "Reds", "Blues", "Reds", "1",  # as listed
        A_NEW_FIFTEEN, *[ONE_COUNTRY, "ENG", ENTER] * 3,
        "1", "7",  # everybody plays everybody
    )
    assert _table(printed) == {"Reds": 2, "Blues": 2, "Reds 3": 2}


def test_a_tournament_of_the_past(play):
    """With the real squads of the year."""
    from rugby_sim.data.sources.historical_six_nations import AVAILABLE_SIX_NATIONS_YEARS
    from rugby_sim.tournament import list_tournaments

    past_six_nations = str(len(list_tournaments()) + 1 + 2)  # after the World Cups of 2027 and of the past
    year = str(AVAILABLE_SIX_NATIONS_YEARS.index(2012) + 1)
    printed = play(REAL, past_six_nations, year, A_NEW_FIFTEEN, "7")
    assert "2012 Six Nations Championship" in printed
    assert _table(printed) == {name: 5 for name in ("England", "France", "Ireland", "Italy", "Scotland", "Wales")}
