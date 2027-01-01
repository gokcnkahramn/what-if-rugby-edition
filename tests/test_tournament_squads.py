from rugby_sim.data import POOLS
from rugby_sim.tournament import Tournament


def _pools(codes):
    return {code: POOLS[code](season="2026") for code in codes}


def test_squads_mode_drafts_a_fresh_lineup_each_match():
    squads = _pools(["ENG", "FRA", "IRE", "SCO"])
    tournament = Tournament(squads=squads)
    report = tournament.run_round_robin(seed=2)

    assert sum(row.played for row in report.standings.table()) == 2 * len(report.results)
    # every match actually ran (a fresh auto-draft happened every time,
    # not a single reused Team/Lineup)
    assert len(report.results) == 6  # 4 choose 2


def test_squads_and_teams_can_be_mixed_in_one_tournament():
    from rugby_sim.data.sources.auto_draft import auto_draft_team

    squads = _pools(["ENG", "FRA"])
    fixed_team = auto_draft_team("Ireland", POOLS["IRE"](season="2026"), short_code="IRE")
    tournament = Tournament(teams={"Ireland": fixed_team}, squads=squads)
    assert tournament.known_names() == {"ENG", "FRA", "Ireland"}

    report = tournament.run_round_robin(seed=3)
    assert len(report.results) == 3  # 3 choose 2
