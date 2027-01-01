"""What a season of a country is made of, and who can play in it."""

from rugby_sim.data.sources.pool_builder import build_season_pool, build_widest_season_pool
from rugby_sim.tournament.season_plan import plan_for_a_nation


def test_season_plan_resolves_six_nations_block_for_a_tier1_union():
    blocks = plan_for_a_nation("IRE", 2026)
    assert any(b.kind == "real" and b.key == "six_nations" for b in blocks)
    six_nations = next(b for b in blocks if b.key == "six_nations")
    assert "Ireland" in six_nations.team_names
    assert len(six_nations.team_names) == 6


def test_season_plan_includes_rugby_championship_even_for_a_non_participant_nation():
    # Scotland never plays in the Rugby Championship, but (Ask 1) every
    # real tournament block with data for that year must still be included
    # and fully simulated, so the shared rankings tracker moves for every
    # union the real calendar actually had matches for that year - not
    # just the ones the chosen nation personally played in.
    blocks = plan_for_a_nation("SCO", 2025)
    assert any(b.kind == "real" and b.key == "six_nations" for b in blocks)
    rc = next((b for b in blocks if b.key == "rugby_championship"), None)
    assert rc is not None, "expected a Rugby Championship block for Scotland's 2025 season"
    assert "Scotland" not in rc.team_names
    for team in ("New Zealand", "South Africa", "Australia", "Argentina"):
        assert team in rc.team_names


def test_season_plan_does_not_crash_on_nations_championship_block_lookup():
    # The Nations Championship (new in 2026) has no real fixture data in
    # the dataset yet, so it should simply produce no block for 2026 - the
    # no-data path must not error, and every other block (e.g. Six Nations)
    # must still resolve normally alongside it.
    blocks = plan_for_a_nation("IRE", 2026)
    nc = next((b for b in blocks if b.key == "nations_championship"), None)
    if nc is not None:
        # Real data has since appeared - confirm it's included like any
        # other block, properly named and team-populated.
        assert nc.kind == "real"
        assert len(nc.team_names) > 0
    assert any(b.kind == "real" and b.key == "six_nations" for b in blocks)


def test_season_plan_unknown_union_raises():
    try:
        plan_for_a_nation("ZZZ", 2026)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_build_widest_season_pool_is_at_least_as_big_as_plain_season_pool():
    # Ireland is covered by 12d/13a's league-wide uncapped pool (URC), so
    # the widest pool should be materially larger than the capped-only one.
    capped = build_season_pool("IRE", 2026)
    widest = build_widest_season_pool("IRE", 2026)
    assert len(widest) >= len(capped)
    capped_names = {p.name.strip().lower() for p in capped}
    widest_names = {p.name.strip().lower() for p in widest}
    assert capped_names <= widest_names


def test_build_widest_season_pool_graceful_noop_for_uncovered_union():
    # A union `uncapped_pool` doesn't cover at all should just fall back to
    # the plain capped pool, not crash.
    capped = build_season_pool("JPN", 2026)
    widest = build_widest_season_pool("JPN", 2026)
    assert len(widest) >= len(capped)
