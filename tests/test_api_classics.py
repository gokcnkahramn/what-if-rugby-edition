"""Classic Matches on the server: the list, both squads of a match, and the stars that are
kept from one day to the next."""

import json

import pytest

from rugby_sim import api_classic_matches
from rugby_sim.data.classics import CLASSIC_MATCHES
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.match_sessions import SESSIONS
from tests.app_client import get, make_team, play_out, post

A_CLASSIC = "rwc_2015_pool"  # Japan v South Africa, and it is about Japan
OBJECTIVES = {one.id: one for one in CLASSIC_MATCHES}[A_CLASSIC].objectives


@pytest.fixture(autouse=True)
def progress_file(tmp_path, monkeypatch):
    file = tmp_path / "classic_match_progress.json"
    monkeypatch.setattr(api_classic_matches, "_CLASSIC_PROGRESS_PATH", file)
    return file


def _played(classic: str, engine: str = "old", **more) -> tuple:
    """(what the start of it answers, the id of a match that has been played to the end)"""
    start = post(f"/api/classic_matches/{classic}/start")
    mine, theirs = make_team(start["focus"]["name"], start["focus"]["pool"], code=start["focus"]["code"]), start["auto"]["team_id"]
    home, away = (mine, theirs) if start["match"]["focus_team"] == "home" else (theirs, mine)
    match = post("/api/match_session", home_team_id=home, away_team_id=away, seed=1, engine=engine, **more)["id"]
    play_out(SESSIONS[match])
    return start, match


def _listed(classic: str) -> dict:
    return next(one for matches in get("/api/classic_matches")["tournaments"].values() for one in matches if one["id"] == classic)


def test_every_match_is_listed_with_what_there_is_to_do():
    classics = get("/api/classic_matches")
    assert classics["mode"] == "3" and set(classics["tournaments"]) == {"rwc", "six_nations", "rugby_championship"}
    everything = [one for matches in classics["tournaments"].values() for one in matches]
    assert len(everything) == len(CLASSIC_MATCHES)
    for one in everything:
        assert one["focus_team"] in ("home", "away") and one["best_stars"] == 0
        assert [objective["tier"] for objective in one["objectives"]].count("base") >= 3 and len(one["objectives"]) >= 5
        assert one["home_advantage_for"] in (None, one["home_name"], one["away_name"])


def test_both_squads_of_a_match_and_the_weather_of_that_day():
    start = post(f"/api/classic_matches/{A_CLASSIC}/start")
    assert (start["focus"]["name"], start["focus"]["code"], start["auto"]["name"]) == ("Japan", "JPN", "South Africa")
    assert len(start["focus"]["pool"]) >= 23 and "Ayumu Goromaru" in [p["name"] for p in start["focus"]["pool"]]
    assert start["weather"]["real_conditions"] in ("dry", "wet", "windy")
    assert "unknown classic match" in post("/api/classic_matches/nosuch/start", status=404)["error"]


@pytest.mark.parametrize("engine", ["old", "spatial"])
def test_a_match_that_is_over_earns_its_stars(engine, progress_file):
    _, match = _played(A_CLASSIC, engine)
    verdict = post(f"/api/classic_matches/{A_CLASSIC}/complete", match_session_id=match)
    result = SESSIONS[match].result()
    reached = [one.key for one in OBJECTIVES if one.tier == "base" and one.check(result)]
    assert [one["key"] for one in verdict["objectives_passed"]] == reached
    assert (verdict["stars"], verdict["star_cap"]) == (min(3, len(reached)), 3)
    assert _listed(A_CLASSIC)["best_stars"] == verdict["best_stars"] == verdict["stars"]
    assert json.loads(progress_file.read_text(encoding="utf-8"))["completed"][A_CLASSIC]["stars"] == verdict["stars"]


def test_the_best_attempt_is_kept(progress_file):
    progress_file.write_text(json.dumps({"mode": "3", "completed": {A_CLASSIC: {"stars": 3, "objectives_passed": ["all"]}}}), encoding="utf-8")
    _, match = _played(A_CLASSIC)
    SESSIONS[match].result().score_away = 200  # a day to forget for Japan
    verdict = post(f"/api/classic_matches/{A_CLASSIC}/complete", match_session_id=match)
    assert verdict["stars"] < 3 == verdict["best_stars"] == _listed(A_CLASSIC)["best_stars"]


def test_stars_of_an_older_file_are_still_there(progress_file):
    """The number of points was a part of the name then, and some have changed since."""
    old = {"stars": 2, "objectives_passed": ["win:South Africa", "win_margin:South Africa:1"]}
    progress_file.write_text(json.dumps({"mode": "3", "completed": {"rwc_2023_qf": old}}), encoding="utf-8")
    listed = _listed("rwc_2023_qf")
    assert set(listed["best_objectives_passed"]) <= {one["key"] for one in listed["objectives"]} and listed["best_stars"] == 2


def test_five_stars_ask_for_more_than_three():
    assert post("/api/classic_matches/settings", mode="5") == {"mode": "5"} and get("/api/classic_matches")["mode"] == "5"
    _, match = _played(A_CLASSIC)
    verdict = post(f"/api/classic_matches/{A_CLASSIC}/complete", match_session_id=match)
    assert verdict["star_cap"] == 5
    assert len(verdict["objectives_passed"]) + len(verdict["objectives_failed"]) == len(OBJECTIVES)
    assert "must be '3' or '5'" in post("/api/classic_matches/settings", status=400, mode="4")["error"]


def test_only_a_match_that_is_over_counts():
    address = f"/api/classic_matches/{A_CLASSIC}/complete"
    start = post(f"/api/classic_matches/{A_CLASSIC}/start")
    team = start["auto"]["team_id"]
    match = post("/api/match_session", home_team_id=team, away_team_id=team)["id"]
    assert "hasn't finished" in post(address, status=400, match_session_id=match)["error"]
    assert "is gone" in post(address, status=404)["error"]


def test_stars_can_be_given_back(progress_file):
    done = {name: {"stars": 2, "objectives_passed": []} for name in (A_CLASSIC, "rwc_1995_final")}
    progress_file.write_text(json.dumps({"mode": "5", "completed": done}), encoding="utf-8")
    assert set(post("/api/classic_matches/reset_progress", match_id=A_CLASSIC)["completed"]) == {"rwc_1995_final"}
    assert post("/api/classic_matches/reset_progress")["completed"] == {}
    assert get("/api/classic_matches")["mode"] == "5"  # that is a setting, not a success


def test_a_file_that_cannot_be_read_does_not_stop_the_page(progress_file):
    progress_file.write_text("{ not json", encoding="utf-8")
    assert _listed(A_CLASSIC)["best_stars"] == 0


@pytest.mark.parametrize("classic, needs_a_winner", [("rwc_1995_final", True), ("rwc_2011_pool", False)])
def test_a_final_that_stays_level_is_decided_by_kicks(monkeypatch, classic, needs_a_winner):
    monkeypatch.setattr(MatchEngine, "_resolve_drive", lambda self, attacking, defending: None)  # nobody ever scores
    assert _listed(classic)["must_have_winner"] == needs_a_winner
    _, match = _played(classic, decide_winner=needs_a_winner)
    report = get(f"/api/match_session/{match}/report")
    assert report["score"] == {"home": 0, "away": 0}
    assert bool(report["shootout"]) == needs_a_winner
