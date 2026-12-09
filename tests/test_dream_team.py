"""Verification for the real World Rugby Men's 15s Dream Team of the Year
(see `rugby_sim/data/dream_team.py`'s own module docstring) - a curated,
real-sourced squad (verified against the official announcement graphic for
2026, not scraped/guessed), scoped to Friendly/Draft/Custom Tournament
modes only, never Tournament/Season mode."""

import pytest

from rugby_sim import webapp
from rugby_sim.data.dream_team import (
    DREAM_TEAM_2026,
    available_dream_team_years,
    get_dream_team_pool,
)
from rugby_sim.models.position import Position


def _client():
    webapp.app.config["TESTING"] = True
    return webapp.app.test_client()


def test_available_years_includes_2026():
    assert available_dream_team_years() == [2026]


def test_2026_squad_covers_all_15_real_positions_with_no_duplicates():
    positions = [e.position for e in DREAM_TEAM_2026]
    assert len(positions) == 15
    assert set(positions) == set(Position)


def test_get_dream_team_pool_returns_real_cross_referenced_attributes():
    pool = get_dream_team_pool(2026)
    assert len(pool) == 15
    names = {p.name for p in pool}
    assert "Antoine Dupont" in names
    assert "Jordie Barrett" in names
    for p in pool:
        assert p.data_source != "manual"
        assert 1 <= p.rating_at(p.natural_position) <= 100
        assert str(2026) in p.notes or "2026" in p.notes


def test_get_dream_team_pool_rejects_an_unknown_year():
    with pytest.raises(ValueError):
        get_dream_team_pool(1999)


def test_api_dream_team_years_and_pool_endpoints():
    client = _client()
    years = client.get("/api/dream_team/years").get_json()
    assert years["years"] == [2026]

    pool = client.get("/api/dream_team/2026").get_json()
    assert len(pool) == 15
    assert {p["natural_position"] for p in pool} == {pos.value for pos in Position}

    missing = client.get("/api/dream_team/1999")
    assert missing.status_code == 404


def test_api_competition_logos_includes_world_rugby():
    client = _client()
    logos = client.get("/api/competition_logos").get_json()["logos"]
    assert "world_rugby" in logos


def test_draft_start_accepts_dream_team_years():
    client = _client()
    res = client.post("/api/draft/start", json={
        "codes": ["ENG", "FRA"], "dream_team_years": [2026],
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["session_id"]
