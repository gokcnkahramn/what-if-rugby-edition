from rugby_sim.competition_json import EVERY_UNION, competition_json
from rugby_sim.data.national_teams import POOLS
from rugby_sim.data.sources.union_registry import NATION_DISPLAY, NON_RANKED_CODES
from rugby_sim.tournament.availability import TournamentAvailability
from rugby_sim.tournament.rankings import TeamRankingTracker
from rugby_sim.tournament.report import TournamentReport
from tests.squads import empty_result
from tests.test_data_pipeline import assert_nobody_is_listed_twice


def test_lions_and_pacific_islanders_are_registered_pools():
    assert "LIO" in POOLS
    assert "PAC" in POOLS
    assert NATION_DISPLAY["LIO"] == "British & Irish Lions"
    assert NATION_DISPLAY["PAC"] == "Pacific Islanders"
    assert {"BAR", "LIO", "PAC"} <= NON_RANKED_CODES


def test_lions_pool_is_real_and_non_trivial():
    pool = POOLS["LIO"]()
    assert len(pool) >= 30
    assert_nobody_is_listed_twice(pool)
    # Real, well-known 2025 tour squad members.
    assert any(p.name == "Maro Itoje" for p in pool)
    # Every player keeps their own real national eligibility - selection
    # for the Lions doesn't change it.
    nations = {p.nation for p in pool}
    assert nations <= {"England", "Ireland", "Scotland", "Wales"}


def test_pacific_islanders_pool_is_real_and_non_trivial():
    pool = POOLS["PAC"]()
    assert len(pool) >= 20
    assert_nobody_is_listed_twice(pool)
    nations = {p.nation for p in pool}
    assert nations <= {"Fiji", "Samoa", "Tonga"}


def test_sides_for_one_tour_are_in_no_world_ranking():
    results = [empty_result("Barbarians", "New Zealand", score_home=20, score_away=30), empty_result("Ireland", "British & Irish Lions")]
    rankings = TeamRankingTracker()
    for result in results:
        rankings.record_result(result.home.name, result.away.name, result.score_home, result.score_away)
    ranking = competition_json("Tour", TournamentReport("Tour", results=results), TournamentAvailability(), rankings, ranked=EVERY_UNION)["ranking"]
    assert not {row["team"] for row in ranking} & {"Barbarians", "British & Irish Lions", "Pacific Islanders"}
    [new_zealand] = [row for row in ranking if row["team"] == "New Zealand"]
    assert (new_zealand["won"], new_zealand["drawn"], new_zealand["lost"]) == (0, 0, 0)  # nothing to gain there


def test_pacific_islanders_2008_pool_uses_real_rugby08_data_where_it_exists():
    """The 2008 Pacific Islanders tour exactly overlaps EA Sports Rugby
    08's own roster era - confirms the rugby08_dataset tier is wired in
    here, not just the pre-2018-national-team historical pipelines."""
    from rugby_sim.data.sources.invitational_squads import build_pacific_islanders_pool
    pool = build_pacific_islanders_pool()
    assert pool
    assert any(p.data_source == "rugby08_dataset" for p in pool)
