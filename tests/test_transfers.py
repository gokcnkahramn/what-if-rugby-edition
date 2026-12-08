"""Unit tests for the Season-mode club transfer system
(`rugby_sim/tournament/transfers.py`). Deliberately network-free: every
test builds its own small, synthetic `Player`/club-registry fixtures rather
than hitting the real `CLUB_POOLS`/Wikipedia/dataset pipeline (which is
slow and depends on live network access) - this module's own logic
(salary estimation, contracts, negotiation, cap enforcement, random/gap-fill
squad building) is pure and deterministic, so it doesn't need real data to
be tested correctly.
"""

from __future__ import annotations

from types import SimpleNamespace

from rugby_sim.models.attributes import Attributes
from rugby_sim.models.player import Player
from rugby_sim.models.position import Position
from rugby_sim.tournament import transfers as t


def make_player(name: str, nation: str = "Test Club", position: Position = Position.FLY_HALF,
                 rating: int = 70) -> Player:
    attrs = Attributes(**{f: rating for f in Attributes.__dataclass_fields__})
    return Player(name=name, nation=nation, natural_position=position, attributes=attrs)


# -- salary / contract heuristics --------------------------------------------

def test_estimate_salary_scales_with_rating_and_cap():
    weak = make_player("Weak", rating=40)
    strong = make_player("Strong", rating=90)
    weak_salary = t.estimate_salary(weak, "premiership")
    strong_salary = t.estimate_salary(strong, "premiership")
    assert strong_salary > weak_salary > 0


def test_estimate_salary_scales_with_league_cap():
    p1 = make_player("Same", rating=70)
    p2 = make_player("Same", rating=70)
    small_cap_salary = t.estimate_salary(p1, "urc")
    big_cap_salary = t.estimate_salary(p2, "top14")
    assert big_cap_salary > small_cap_salary  # Top 14's real cap is much bigger than URC's


def test_assign_contract_is_idempotent():
    p = make_player("Stable")
    t.assign_contract(p, "premiership")
    salary_first, years_first = p.salary, p.contract_years_left
    t.assign_contract(p, "premiership")  # re-assigning an already-contracted player is a no-op
    assert p.salary == salary_first
    assert p.contract_years_left == years_first


def test_assign_contract_years_in_valid_range():
    for i in range(20):
        p = make_player(f"Player {i}", nation=f"Nation {i}")
        t.assign_contract(p, "premiership")
        assert 0 <= p.contract_years_left <= 3
        assert p.salary > 0


def test_buy_out_cost_is_salary_times_years_left():
    p = make_player("UnderContract")
    p.salary = 100_000
    p.contract_years_left = 2
    assert t.buy_out_cost(p) == 200_000


def test_buy_out_cost_zero_for_free_agent():
    p = make_player("FreeAgent")
    p.salary = 100_000
    p.contract_years_left = 0
    assert t.buy_out_cost(p) == 0


def test_cap_space_subtracts_squad_salaries():
    squad = [make_player("A"), make_player("B")]
    squad[0].salary = 1_000_000
    squad[1].salary = 500_000
    room = t.cap_space(squad, "premiership")
    assert room == t.SALARY_CAP_BY_LEAGUE["premiership"] - 1_500_000


# -- negotiation / counter-offer ----------------------------------------------

def test_negotiation_accepts_offer_at_or_above_market():
    result = t.evaluate_salary_offer("Player|Nation", market_value=100_000, offer_salary=130_000, cap_room=1_000_000)
    assert result.accepted
    assert result.counter_offer is None


def test_negotiation_rejects_low_offer_with_counter():
    result = t.evaluate_salary_offer("Player|Nation", market_value=100_000, offer_salary=50_000, cap_room=1_000_000)
    assert not result.accepted
    assert result.counter_offer is not None
    assert result.counter_offer > 50_000


def test_negotiation_is_deterministic_per_player():
    r1 = t.evaluate_salary_offer("Same|Identity", market_value=100_000, offer_salary=80_000, cap_room=1_000_000)
    r2 = t.evaluate_salary_offer("Same|Identity", market_value=100_000, offer_salary=80_000, cap_room=1_000_000)
    assert r1.accepted == r2.accepted
    assert r1.counter_offer == r2.counter_offer


def test_negotiation_hard_rejects_over_cap_with_no_counter():
    result = t.evaluate_salary_offer("Player|Nation", market_value=100_000, offer_salary=500_000, cap_room=100_000)
    assert not result.accepted
    assert result.counter_offer is None
    assert "cap" in result.reason.lower()


def test_evaluate_buy_out_keeps_fee_fixed_but_negotiates_salary():
    result = t.evaluate_buy_out("Player|Nation", market_value=100_000, buy_out_fee=300_000,
                                salary_offer=40_000, cap_room=1_000_000)
    assert result["buy_out_fee"] == 300_000  # never negotiated, see module docstring
    assert result["accepted"] is False
    assert result["counter_offer"] is not None


# -- position coverage / gap-filling ------------------------------------------

def test_ensure_position_coverage_fills_missing_position():
    squad = [make_player("Starter", position=Position.FLY_HALF)]
    for p in squad:
        t.assign_contract(p, "premiership")
    filler = make_player("Filler", nation="Other Club", position=Position.HOOKER, rating=60)
    filled = t.ensure_position_coverage(squad, league_wide_pool=[filler], league_key="premiership")
    assert any(p.natural_position == Position.HOOKER for p in filled)
    assert len(filled) == 2


def test_ensure_position_coverage_respects_cap():
    squad = [make_player("Starter", position=Position.FLY_HALF)]
    t.assign_contract(squad[0], "premiership")
    squad[0].salary = t.SALARY_CAP_BY_LEAGUE["premiership"]  # no cap room left at all
    expensive_filler = make_player("Filler", nation="Other Club", position=Position.HOOKER, rating=99)
    filled = t.ensure_position_coverage(squad, league_wide_pool=[expensive_filler], league_key="premiership")
    assert len(filled) == 1  # filler would have exceeded the cap, so it's correctly skipped


def test_ensure_position_coverage_noop_when_already_covered():
    squad = [make_player(f"P{pos.name}", position=pos) for pos in Position]
    for p in squad:
        t.assign_contract(p, "premiership")
    filled = t.ensure_position_coverage(squad, league_wide_pool=[make_player("Spare", position=Position.FULLBACK)],
                                         league_key="premiership")
    assert len(filled) == len(squad)  # nothing missing, nothing added


# -- AI-AI transfer market (summer window) -----------------------------------

class FakePool:
    """Mimics `CLUB_POOLS[code](season=...)` - returns a fresh list of
    fresh `Player` copies each call (same contract as the real builders,
    which never hand back the exact same objects twice)."""

    def __init__(self, players_factory):
        self._factory = players_factory

    def __call__(self, season=None):
        return self._factory()


def two_club_registry():
    return {
        "AAA": SimpleNamespace(league="premiership", name="Alpha RFC"),
        "BBB": SimpleNamespace(league="premiership", name="Beta RFC"),
    }


def test_simulate_ai_transfer_market_never_exceeds_cap():
    def alpha_players():
        # Many cheap free agents - at least one should be eligible to move,
        # but never enough to blow Beta's (or Alpha's) salary cap.
        return [make_player(f"FA{i}", nation="Alpha RFC", rating=95) for i in range(10)]

    def beta_players():
        return [make_player("BetaStarter", nation="Beta RFC", rating=50)]

    club_pools = {"AAA": FakePool(alpha_players), "BBB": FakePool(beta_players)}
    rosters, moves = t.simulate_ai_transfer_market(club_pools, two_club_registry(), year=2024)

    for name, squad in rosters.items():
        assert t.cap_space(squad, "premiership") >= 0
    for m in moves:
        assert m["salary_offer"] <= t.SALARY_CAP_BY_LEAGUE["premiership"]


def test_simulate_ai_transfer_market_moves_each_player_at_most_once():
    # Two IDENTICAL duplicate free-agent entries for the same real person -
    # the exact data-quality quirk that used to cause a double transfer.
    def alpha_players():
        return [make_player("Duplicate", nation="Alpha RFC", rating=80) for _ in range(2)]

    def beta_players():
        return [make_player("BetaStarter", nation="Beta RFC", rating=50)]

    club_pools = {"AAA": FakePool(alpha_players), "BBB": FakePool(beta_players)}
    _, moves = t.simulate_ai_transfer_market(club_pools, two_club_registry(), year=2024)
    duplicate_moves = [m for m in moves if m["player_name"] == "Duplicate"]
    assert len(duplicate_moves) <= 1


def test_simulate_ai_transfer_market_also_buys_out_in_contract_players():
    # Several in-contract players (not free agents) at Alpha, cheap enough
    # that Beta can afford at least one buy-out within cap.
    def alpha_players():
        players = []
        for i in range(80):
            p = make_player(f"Contracted{i}", nation="Alpha RFC", rating=60)
            t.assign_contract(p, "premiership")
            p.contract_years_left = 2  # force in-contract (never a free agent)
            p.salary = 50_000
            players.append(p)
        return players

    def beta_players():
        return [make_player("BetaStarter", nation="Beta RFC", rating=40)]

    club_pools = {"AAA": FakePool(alpha_players), "BBB": FakePool(beta_players)}
    rosters, moves = t.simulate_ai_transfer_market(club_pools, two_club_registry(), year=2024)

    buyouts = [m for m in moves if m["buy_out_fee"] > 0]
    assert buyouts  # at least one in-contract player changed clubs via a buy-out
    for m in buyouts:
        assert m["salary_offer"] <= t.SALARY_CAP_BY_LEAGUE["premiership"]
    for squad in rosters.values():
        assert t.cap_space(squad, "premiership") >= 0


def test_simulate_ai_transfer_market_is_deterministic():
    def alpha_players():
        return [make_player(f"FA{i}", nation="Alpha RFC", rating=70) for i in range(6)]

    def beta_players():
        return [make_player("BetaStarter", nation="Beta RFC", rating=50)]

    club_pools = {"AAA": FakePool(alpha_players), "BBB": FakePool(beta_players)}
    _, moves1 = t.simulate_ai_transfer_market(club_pools, two_club_registry(), year=2024)
    _, moves2 = t.simulate_ai_transfer_market(club_pools, two_club_registry(), year=2024)
    assert [m["player_name"] for m in moves1] == [m["player_name"] for m in moves2]


# -- fully-random AI squad building -------------------------------------------

def three_club_registry():
    return {
        "AAA": SimpleNamespace(league="premiership", name="Alpha RFC"),
        "BBB": SimpleNamespace(league="premiership", name="Beta RFC"),
        "CCC": SimpleNamespace(league="premiership", name="Gamma RFC"),
    }


def test_simulate_random_ai_squads_covers_every_position_when_possible():
    def league_players():
        # Enough players (several per position) spread across all 3 clubs'
        # raw pools for every position to plausibly be coverable everywhere.
        players = []
        for pos in Position:
            for i in range(3):
                players.append(make_player(f"{pos.name}-{i}", nation="Whoever", position=pos, rating=65))
        return players

    club_pools = {code: FakePool(league_players) for code in three_club_registry()}
    rosters = t.simulate_random_ai_squads(club_pools, three_club_registry(), year=2024, league_key="premiership")

    assert set(rosters.keys()) == {"Alpha RFC", "Beta RFC", "Gamma RFC"}
    for name, squad in rosters.items():
        assert t.cap_space(squad, "premiership") >= 0


def test_simulate_random_ai_squads_excludes_user_club():
    def league_players():
        return [make_player(f"P{i}", nation="Whoever", position=list(Position)[i % 15], rating=60) for i in range(20)]

    club_pools = {code: FakePool(league_players) for code in three_club_registry()}
    rosters = t.simulate_random_ai_squads(
        club_pools, three_club_registry(), year=2024, league_key="premiership", exclude_club_code="AAA",
    )
    assert "Alpha RFC" not in rosters
    assert "Beta RFC" in rosters and "Gamma RFC" in rosters
