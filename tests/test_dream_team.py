"""Verification for the real World Rugby Men's 15s Dream Team of the Year
(see `rugby_sim/data/dream_team.py`'s own module docstring) - a curated,
real-sourced squad (verified against the official announcement graphic for
2026, not scraped/guessed), scoped to Friendly/Draft/Custom Tournament
modes only, never Tournament/Season mode."""

import pytest

from rugby_sim.data.dream_team import (
    DREAM_TEAM_2026,
    available_dream_team_years,
    get_dream_team_pool,
)
from rugby_sim.models.position import Position
from tests.app_client import get, post


def test_available_years_includes_2026():
    # Dream Team now covers multiple years (2021-2026), not just the first
    # one ever added - this test only cares that 2026 (the season every
    # other test in this file builds its squad/pool assertions against)
    # is among them, not that it's the only year available.
    assert 2026 in available_dream_team_years()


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


def test_the_pages_get_one_player_for_every_shirt():
    assert 2026 in get("/api/dream_team/years")["years"]
    assert [p["natural_position"] for p in get("/api/dream_team/2026")] == [position.value for position in Position]


def test_a_draft_can_have_them_in_its_pool():
    pool = get("/api/dream_team/2026") + get("/api/pool/ENG") + get("/api/pool/FRA")
    drafted = post("/api/draft/start", player_ids=[p["id"] for p in pool])["remaining_pool"]
    assert {"Antoine Dupont", "Jordie Barrett"} <= {p["name"] for p in drafted}


def test_world_rugby_has_a_logo_for_them():
    assert "world_rugby" in get("/api/competition_logos")["logos"]
