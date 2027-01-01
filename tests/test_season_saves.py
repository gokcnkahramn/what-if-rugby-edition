"""Closing the game in the middle of a season and carrying on with it."""

import pickle

import pytest

from rugby_sim import season_saves
from rugby_sim.api_season import SEASONS_OPEN
from rugby_sim.open_games import close_all
from rugby_sim.saves import list_saves
from rugby_sim.tournament.season_plan import LAST_YEAR
from rugby_sim.webapp_state import _ID_BY_PLAYER, _PLAYER_BY_ID
from tests.app_client import get
from tests.small_season import (
    CLUBS, MATCHES_PER_BLOCK, MY_TEAM, make_pool, new_season, next_stop, play_to_the_end, small_world, start, to_my_next_match,
)


@pytest.fixture(autouse=True)
def _four_clubs(monkeypatch):
    small_world(monkeypatch)


def _restart_game() -> None:
    """Everything the server only keeps in memory is gone."""
    close_all()
    _PLAYER_BY_ID.clear()
    _ID_BY_PLAYER.clear()


def _continue(session_id: str):
    """What the page is told, and the season behind it."""
    return get(f"/api/season/{session_id}"), SEASONS_OPEN.games[session_id]


def _names(players) -> list:
    return [p.name for p in players]


def _fixtures(session) -> list:
    return [(r.home.name, r.away.name, r.scoreline()) for r in session.all_results]


def _next_fixture(session) -> tuple:
    return session.match.setup.home.name, session.match.setup.away.name


def test_a_restart_keeps_results_squad_engine_and_next_match():
    before = new_season(engine="old", tactics={"attack_shape": "backs_heavy"})
    session_id = start(before)
    to_my_next_match(before)
    _restart_game()

    _state, after = _continue(session_id)

    assert after.status == before.status
    assert _fixtures(after) == _fixtures(before)
    assert _next_fixture(after) == _next_fixture(before)
    assert _names(after.squad) == _names(before.squad)
    assert (after.engine, after.tactics) == (before.engine, before.tactics)


def test_the_engine_choice_survives_a_restart():
    before = new_season(engine="spatial")
    session_id = start(before)
    _restart_game()

    _answer, after = _continue(session_id)

    assert after.engine == "spatial"


def test_no_match_is_skipped_or_repeated_after_a_restart_in_the_second_competition():
    session = new_season(blocks=2)
    session_id = start(session)
    while len(session.all_results) < MATCHES_PER_BLOCK + 2:
        next_stop(session)
    _restart_game()

    _answer, session = _continue(session_id)
    play_to_the_end(session)

    assert len(session.all_results) == 2 * MATCHES_PER_BLOCK
    assert [len(part.report.results) for part in session.parts] == [MATCHES_PER_BLOCK] * 2


def test_an_injured_player_is_still_out_after_a_restart():
    session = new_season()
    session_id = start(session)
    next_stop(session)
    victim = next(p for p in session.squad if not session.availability.is_sidelined(MY_TEAM, p))
    result = session.all_results[-1]
    result.injured_players.append((MY_TEAM, victim))
    result.injury_details.append({
        "player": victim.name, "team": MY_TEAM, "minute": 60, "type": "ankle sprain", "severity": "serious", "layoff_matches": 5,
    })
    season_saves.save_season(session)
    _restart_game()

    _answer, session = _continue(session_id)

    same_person = next(p for p in make_pool(MY_TEAM) if p.name == victim.name)
    assert session.availability.is_sidelined(MY_TEAM, same_person)


def test_a_joker_signing_survives_a_restart_and_the_window_does_not_open_again():
    session = new_season()
    session_id = start(session)
    while session.status != "transfer_window":
        next_stop(session)
    joker = session.market.targets()[0]
    assert session.market.offer(joker, 200_000, 1).accepted
    session.continue_to_next_stop()
    joker = joker.name
    assert joker in _names(session.squad)
    _restart_game()

    _answer, session = _continue(session_id)

    assert session.status == "paused"
    assert _names(session.squad).count(joker) == 1


def test_a_restart_at_the_transfer_window_opens_it_again():
    session = new_season()
    session_id = start(session)
    while session.status != "transfer_window":
        next_stop(session)
    _restart_game()

    _answer, session = _continue(session_id)

    assert session.status == "transfer_window"


def test_reloading_the_page_returns_to_the_running_match():
    session = new_season()
    session_id = start(session)

    state, after = _continue(session_id)

    assert after is session
    assert state["fixture"]["match"] == session.match.id


def test_the_list_shows_every_season_and_a_damaged_file_does_not_hide_it(tmp_path):
    session_id = start(new_season())
    (tmp_path / "saves" / "broken.save").write_bytes(b"not a save")

    saves = get("/api/saves")["saves"]

    assert [s["id"] for s in saves] == [session_id]
    assert saves[0]["title"] == f"{MY_TEAM} 2025"


@pytest.mark.parametrize("year, stage", [(2025, "After the season"), (LAST_YEAR, "Matchday 3 of 3")])
def test_a_finished_season_can_be_opened_again(year, stage):
    """Only the last one of a career is over for the list of saved games."""
    session = new_season(year=year)
    session_id = start(session)
    play_to_the_end(session)
    _restart_game()

    state, after = _continue(session_id)

    assert after.status == "finished"
    assert state["now"]["best_player"] is not None
    saved = list_saves("season")[0]
    assert (saved["finished"], saved["stage"]) == (year == LAST_YEAR, stage)
    assert (saved["code"], saved["year"]) == ("urc", year)


def test_an_unknown_save_is_a_normal_error_message():
    assert "is gone" in get("/api/season/nosuchsave", status=404)["error"]


def test_a_save_from_an_earlier_version_is_converted_once(tmp_path):
    """The old format stored finished blocks' results twice and the squad as
    numbers that meant nothing after a restart. One competition came after the
    other then: the first is over, in the second one round is."""
    played = new_season(blocks=2)
    start(played)
    play_to_the_end(played)
    first, second = (part.results for part in played.parts)
    old = {name: getattr(played, name) for name in (
        "nation_code", "year", "blocks", "team_kind", "my_team", "availability", "rankings",
        "status", "error", "seed", "tactics", "favored_player",
    )}
    traded = make_pool(CLUBS[2]) + make_pool(CLUBS[1])[:1]
    old.update(roster_overrides={CLUBS[2]: traded}, transfer_log=[
        {"player_name": traded[-1].name, "from_club": "free agent", "to_club": CLUBS[2], "salary_offer": 9e6, "buy_out_fee": 0, "currency": "¥"}])
    old.update(pool=make_pool(MY_TEAM), uncapped_pool=[], progress=None, current_block_index=1, block_reports=[played.parts[0].report])
    old["all_results"] = first + first + second[:2]
    old["squad_player_ids"] = {MY_TEAM: [101, 102, 103]}
    folder = tmp_path / "season_checkpoints"
    folder.mkdir()
    (folder / "ss1.pkl").write_bytes(pickle.dumps(old))
    for save in list_saves():
        (tmp_path / "saves" / f"{save['id']}.save").unlink()
    _restart_game()

    season_saves.convert_old_checkpoints()
    season_saves.convert_old_checkpoints()

    [save] = list_saves("season")
    _answer, session = _continue(save["id"])
    assert _names(session.squad) == _names(old["pool"])
    assert session.career.moved == {player.key: CLUBS[2] for player in traded}
    assert (session.transfer_log[0]["player_name"], session.transfer_log[0]["from_club"]) == (traded[-1].name, "")
    assert _next_fixture(session) == (second[2].home.name, second[2].away.name)
    play_to_the_end(session)
    now_first, now_second = (part.results for part in session.parts)
    assert [r.scoreline() for r in now_first + now_second[:2]] == [r.scoreline() for r in first + second[:2]]
    assert (folder / "ss1.pkl.converted").exists()
    assert set(CLUBS) == set(session.blocks[0].team_names)
