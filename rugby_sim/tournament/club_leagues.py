"""Domestic club league replay (Premiership/Top14/URC/Super Rugby Pacific)
AND the European cups (Champions Cup/Challenge Cup) - split out of
`tournament.py` since this single real-fixture-replay shape grew large
covering both the plain single-table domestic case and the real-pool-plus-
synthetic-bracket European-cup case. `Tournament.run_real_club` (in
`tournament.py`) is a thin wrapper that just calls `run_real_club(self, ...)`
here - every `self.`-prefixed name below is exactly the same `Tournament`
instance attribute/method it always was."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from ..data.sources.champions_cup_pools import CHAMPIONS_CUP_POOLS
from ..data.sources.champions_cup_pools import QUALIFY_PER_POOL as CHAMPIONS_CUP_QUALIFY_PER_POOL
from ..data.sources.challenge_cup_pools import BRACKET_SIZE as CHALLENGE_CUP_BRACKET_SIZE
from ..data.sources.challenge_cup_pools import CHALLENGE_CUP_POOLS
from ..data.sources.challenge_cup_pools import QUALIFY_PER_POOL as CHALLENGE_CUP_QUALIFY_PER_POOL
from ..data.sources.club_registry import CLUBS_BY_CODE, LEAGUE_DISPLAY_NAMES
from ..engine.match_engine import MatchResult
from .fixtures import Fixture
from .pool_seeding import _european_cup_tiered_seeding
from .real_fixtures import (
    RealFixture, _group_fixtures_into_rounds, borrow_playoff_shape, load_real_club_fixtures,
    split_regular_season_and_playoffs,
)
from .report import BracketRound, TournamentReport
from .standings import Standings
from .tournament_stats import attach_tournament_awards
from .transfers import (
    MATCHDAY_QUALIFICATION_FLAG, apply_qualification_penalties, compute_matchday_qualification,
)


def run_real_club(
    self, league_key: str, season: str, seed: Optional[int] = None,
    mid_season_fraction: Optional[float] = None,
    mid_season_hook: Optional[Callable[[], None]] = None,
    skip_first_n: int = 0,
    preloaded_results: Optional[List[MatchResult]] = None,
) -> TournamentReport:
    """Same shape as `run_real`, for a domestic club league instead of
    an international competition - real fixtures via
    `real_fixtures.load_real_club_fixtures` (matched by team_id, not
    name - see that function's own docstring for why), squads resolved
    from `self.squads` (the caller passes `{club_name: pool}`, built
    from `data.clubs.CLUB_POOLS`, exactly the same `squads=` mode every
    national real-fixture replay already uses).

    `mid_season_fraction`/`mid_season_hook` (Season mode's Phase 2
    "medical joker" mid-season transfer window): `mid_season_hook`, if
    given, is called exactly ONCE, right before fixture index
    `int(len(real_fixtures) * mid_season_fraction)` is played - an
    actual fixture-count fraction rather than a fixed calendar month
    (see `transfers.MID_SEASON_FRACTION`'s own docstring for why: this
    dataset's own season labels can start mid-real-season, so a fixed
    month could fall on fixture #0). The SAME `self.squads` dict is
    still in scope afterward, so if the hook mutates a team's squad
    list in place (e.g. appending a newly-signed player), every
    following `_play` call for that team picks up the new roster with
    no need to split this into two separate tournament runs.

    `skip_first_n`/`preloaded_results` (server-restart checkpoint
    recovery - see `season.run_season`'s own docstring): resumes this
    block from fixture `skip_first_n` onward, instead of simulating
    everything from fixture 0 again - `preloaded_results` are this
    block's own already-recorded `MatchResult`s (same order as the real
    fixture list), fed into the returned report/standings exactly as if
    they'd just been played, rather than re-simulated (both because
    that would double-count them, and because an already-played
    `my_team` fixture was a REAL human-played result that a fresh
    re-simulation could never reproduce anyway)."""
    real_fixtures: List[RealFixture] = load_real_club_fixtures(league_key, season)
    if not real_fixtures:
        raise ValueError(
            f"No fixtures recovered for club league '{league_key}' in {season} - "
            f"the dataset may not cover that season."
        )
    # Real regular-season round-robin table vs. real knockout playoffs
    # (Premiership/Top 14/URC all finish their real season with a
    # top-N playoff bracket - see `split_regular_season_and_playoffs`'s
    # own docstring for how this is told apart without a dataset
    # "stage" column to read it from directly). `regular_count` draws
    # the line: fixture index `< regular_count` counts toward the
    # league table; everything from there on is a knockout fixture.
    #
    # The historical `playoff_rounds` below is used ONLY for its SHAPE
    # (how many rounds, how many matches per round, how many top seeds
    # get a bye into a later round) - never for which real clubs
    # actually met, and never for who actually won each real round.
    # Tournament/Season mode must play out whatever THIS simulation's
    # own regular season and knockout results produced, not force a
    # replay of real history's bracket onto a simulated table that may
    # have produced a completely different top N, nor skip straight to
    # the real historical final regardless of who won the simulated
    # semis (both confirmed live bugs this fixes - a simulated 2nd-
    # place Gloucester was shut out of the semis in favour of the real
    # historical semi-finalists, and the final replayed the real
    # historical pairing even when a different team won a simulated
    # semi).
    if league_key == "champions_cup":
        real_pools = CHAMPIONS_CUP_POOLS.get(season)
        euro_quota_per_pool = CHAMPIONS_CUP_QUALIFY_PER_POOL.get(season)
        euro_bracket_size = euro_quota_per_pool * len(real_pools) if real_pools else None
    elif league_key == "challenge_cup":
        real_pools = CHALLENGE_CUP_POOLS.get(season)
        euro_quota_per_pool = CHALLENGE_CUP_QUALIFY_PER_POOL.get(season)
        euro_bracket_size = CHALLENGE_CUP_BRACKET_SIZE
    else:
        real_pools = None
        euro_quota_per_pool = None
        euro_bracket_size = None
    if real_pools:
        # The generic regular-vs-playoff date-gap heuristic below isn't
        # reliable for either European cup (confirmed live: it leaks
        # real Round-of-16 matches into what it calls "regular season"
        # for several seasons here) - the real pool-stage boundary is
        # known directly instead, from the real pool draw itself: a
        # fixture between two clubs in the SAME real pool is a pool-
        # stage fixture, full stop, regardless of its date. Any fixture
        # between two DIFFERENT pools' clubs is a real knockout match -
        # excluded entirely, since (same honesty convention
        # `run_rugby_europe_championship`/`run_pacific_nations_cup` use)
        # the knockout stage below is always OUR OWN simulated
        # construction from THIS run's own pool standings, never a
        # replay of the real historical knockout pairing/result.
        pool_of_team_for_split = {team: pool for pool, teams in real_pools.items() for team in teams}
        regular_fixtures = [
            fx for fx in real_fixtures
            if pool_of_team_for_split.get(fx.home) == pool_of_team_for_split.get(fx.away)
            and pool_of_team_for_split.get(fx.home) is not None
        ]
        # Real bracket shape is always a 16-team single-elimination
        # knockout (R16 -> QF -> SF -> Final) for EITHER cup, every era
        # checked (confirmed live) - hardcoded directly rather than
        # borrowed from any season's data, since (as above) this
        # season's own real knockout fixtures can't be trusted to
        # define it reliably either. Some eras (Challenge Cup 2021's
        # 3-pool-of-5 draw, 15 real clubs total) genuinely can't fill
        # all 16 slots even with the cross-competition-overflow
        # approximation `_european_cup_tiered_seeding` already does -
        # for those, the field shrinks to however many real clubs
        # actually exist, with the shortfall handled as ordinary
        # single-elimination byes (the usual real-world mechanism for
        # a non-power-of-two entrant count), not a broken bracket.
        total_real_teams = sum(len(v) for v in real_pools.values())
        effective_target = min(euro_bracket_size, total_real_teams)
        bracket_pow2 = 1
        while bracket_pow2 < effective_target:
            bracket_pow2 *= 2
        byes = bracket_pow2 - effective_target
        round0_team_count = effective_target - byes
        playoff_rounds = []
        if round0_team_count:
            playoff_rounds.append([
                RealFixture(
                    home=f"_cc_slot_{2 * j}", away=f"_cc_slot_{2 * j + 1}",
                    date="", match_id="", competition_id=None,
                )
                for j in range(round0_team_count // 2)
            ])
        round_size = bracket_pow2 // 4
        bye_names_left = byes
        first_later_round = True
        while round_size >= 1:
            fixtures = []
            for j in range(round_size):
                home = f"_cc_slot_{2 * j}"
                away = f"_cc_slot_{2 * j + 1}"
                if first_later_round:
                    if bye_names_left > 0:
                        home = f"_cc_slot_bye_{bye_names_left}"
                        bye_names_left -= 1
                    if bye_names_left > 0:
                        away = f"_cc_slot_bye_{bye_names_left}"
                        bye_names_left -= 1
                fixtures.append(RealFixture(
                    home=home, away=away, date="", match_id="", competition_id=None,
                ))
            playoff_rounds.append(fixtures)
            first_later_round = False
            round_size //= 2
    else:
        regular_fixtures, playoff_rounds = split_regular_season_and_playoffs(real_fixtures)
        # `season`'s own real playoff tail can genuinely be empty (an
        # in-progress/future real season hasn't reached its real knockout
        # stage yet, even though its full regular-season schedule is
        # already known) - borrow just the SHAPE from the most recent real
        # prior season that had one, so a simulated season that finishes
        # its own full regular season still gets a real-format knockout
        # stage instead of silently stopping at the table (see
        # `borrow_playoff_shape`'s own docstring).
        if not playoff_rounds:
            playoff_rounds = borrow_playoff_shape(league_key, season)
    regular_count = len(regular_fixtures)
    team_names = sorted({f.home for f in real_fixtures} | {f.away for f in real_fixtures})
    # Tells `_play`/`_legacy_rating_for` these fixture-side names are
    # real clubs, not unions - routes them to `club_strength.
    # club_legacy_rating` instead of the nation ranking/squad blend.
    self.club_code_by_name = {
        entry.name: code for code, entry in CLUBS_BY_CODE.items() if entry.name in team_names
    }
    # Champions Cup: real pool membership (hardcoded per season - see
    # `champions_cup_pools.py`'s own docstring for why it can't be
    # recovered from fixture data the way Rugby Europe Championship's
    # can) replaces the single combined table every OTHER league here
    # correctly uses - a flat 24-team table ranks clubs from entirely
    # different, unequal-strength real pools against each other, and
    # (more importantly) the real knockout stage qualifies a GUARANTEED
    # quota per pool, never "the best N by one combined ranking" - see
    # `_european_cup_tiered_seeding`'s own docstring for the full bug
    # this fixes.
    # (`real_pools` itself was already computed above, before the
    # regular/playoff split, since that split needed it too.)
    if real_pools:
        pool_of_team = {team: pool for pool, teams in real_pools.items() for team in teams}
        pool_standings = {pool: Standings(sorted(teams)) for pool, teams in real_pools.items()}
    standings = Standings(team_names) if not real_pools else None
    display_name = league_key.replace("_", " ").title()
    # Same "which real round is this fixture in" grouping `run_real`
    # uses, scoped to just the regular season (the knockout loop below
    # already sets its own per-round stage label, e.g. "Semi-final").
    regular_rounds = _group_fixtures_into_rounds(regular_fixtures)
    regular_round_of_fixture: Dict[int, int] = {}
    for round_idx, rnd in enumerate(regular_rounds):
        for fx in rnd:
            regular_round_of_fixture[id(fx)] = round_idx + 1
    total_regular_rounds = len(regular_rounds)
    self.current_stage = display_name
    if real_pools:
        self.current_pools = pool_standings
    else:
        self.current_standings = standings
    # Phase 2 (see `transfers.py`) live snapshot - rebuilt after every
    # regular-season match already played (below), empty until then/for a
    # league with no implemented matchday rule.
    self.current_qualification: Dict[str, object] = {}
    results = list(preloaded_results or [])

    def _record_result(r: MatchResult) -> None:
        if real_pools:
            pool_standings[pool_of_team[r.home.name]].add_result(r)
        else:
            standings.add_result(r)

    for idx, r in enumerate(results):
        if idx < regular_count:
            _record_result(r)
    mid_index = int(len(real_fixtures) * mid_season_fraction) if mid_season_fraction is not None else None
    # A checkpoint restore never re-asks a mid-season window that had
    # already fired (or was already due) before the restart - the safe
    # default is "don't surprise the user with a duplicate pause",
    # never fire it twice for the same season.
    hook_fired = mid_season_hook is None or (mid_index is not None and skip_first_n > mid_index)
    for i in range(regular_count):
        if i < skip_first_n:
            continue
        fx = regular_fixtures[i]
        round_no = regular_round_of_fixture.get(id(fx))
        self.current_stage = (
            f"{display_name} - Matchday {round_no} of {total_regular_rounds}"
            if round_no else display_name
        )
        if not hook_fired and mid_index is not None and i == mid_index:
            hook_fired = True
            mid_season_hook()
        result = self._play(
            fx.home, fx.away, seed=None if seed is None else seed + i,
            home_advantage_for=fx.home, decide_winner=False,
        )
        results.append(result)
        _record_result(result)
        if not real_pools and league_key in MATCHDAY_QUALIFICATION_FLAG:
            self.current_qualification = compute_matchday_qualification(results[:i + 1], league_key)

    # Phase 2 (Season mode) - real matchday-squad EQP/JIFF season-average
    # compliance, read straight off the regular season's own already-played
    # `MatchResult`s (see `transfers.py`'s own "Phase 2" docstring section
    # for why this is safe to compute here, after every regular-season
    # fixture is already final, rather than during squad selection).
    # Scoped to `not real_pools` only - the European cups' own real
    # EQP/JIFF compliance is a domestic-league fact, not a cup one, and
    # `standings` is `None` for a real-pools competition anyway.
    qualification_report: Dict[str, object] = {}
    if not real_pools and league_key in MATCHDAY_QUALIFICATION_FLAG:
        first_season_club_names = {
            entry.name for code, entry in CLUBS_BY_CODE.items()
            if entry.name in team_names and entry.first_season == season
        }
        qualification_report = compute_matchday_qualification(
            results[:regular_count], league_key, first_season_club_names=first_season_club_names,
        )
        apply_qualification_penalties(qualification_report, standings)
        self.current_qualification = qualification_report

    # -- Knockout bracket: reseed from THIS simulation's own final
    # table (see the comment above `playoff_rounds`). Only the real
    # bracket SHAPE is reused - every one of these 3 leagues' own real
    # format (Premiership top4, Top 14 top6 w/ barrages, URC top8) is
    # genuinely fixed by competition rules, so that structure (round
    # count, matches per round, which top seeds get a bye straight into
    # a later round) is safe to reuse; the team at each slot, and who
    # advances to face whom, comes entirely from this run's own results.
    bracket: List[BracketRound] = []
    champion: Optional[str] = None
    if playoff_rounds:
        all_playoff_teams = {t for rnd in playoff_rounds for fx in rnd for t in (fx.home, fx.away)}
        round0_team_count = len({t for fx in playoff_rounds[0] for t in (fx.home, fx.away)})
        n_playoff_teams = len(all_playoff_teams)
        bye_count = n_playoff_teams - round0_team_count

        if real_pools:
            # Real guaranteed-quota-per-pool qualification (see
            # `_european_cup_tiered_seeding`'s own docstring) - NOT the
            # best `n_playoff_teams` by one combined ranking, which is
            # exactly the bug this replaces.
            seeded_teams = _european_cup_tiered_seeding(
                pool_standings, euro_quota_per_pool,
                total_needed=effective_target if league_key == "challenge_cup" else None,
            )
        else:
            # Best-to-worst by THIS simulation's own final league table -
            # the top `n_playoff_teams` overall, regardless of whether
            # that club happened to be a real historical playoff team
            # (that's exactly the leftover historical bias this fix
            # removes: `all_playoff_teams` above is only ever used to
            # size/shape the bracket, not to decide who's actually in it).
            seeded_teams = [row.team for row in standings.table()][:n_playoff_teams]
        seed_of = {team: idx for idx, team in enumerate(seeded_teams)}
        bye_seeded = seeded_teams[:bye_count]
        round0_seeded = seeded_teams[bye_count:]

        def _pair_by_seed(contenders: List[str]) -> List[tuple]:
            ordered = sorted(contenders, key=lambda t: seed_of[t])
            k = len(ordered)
            return [(ordered[j], ordered[k - 1 - j]) for j in range(k // 2)]

        preloaded_playoff_results = results[regular_count:] if preloaded_results else []
        playoff_fixture_counter = 0
        carried: List[str] = round0_seeded
        for round_idx, historical_rnd in enumerate(playoff_rounds):
            if round_idx == 0:
                contenders = carried
            elif round_idx == 1:
                contenders = carried + bye_seeded
            else:
                contenders = carried
            pairs = _pair_by_seed(contenders)

            # Stage names by real distance-from-the-final (1 = Final, 2
            # = Semi-final, ...) by BOTH distance-from-final and that
            # round's own match count - distance alone isn't enough:
            # Top 14's real top-6 format plays its OWN round of 2
            # matches/4 teams twice in a row (first the "barrage"
            # play-in - the two already-qualified top 2 seeds sit it
            # out - then the true semi-final including those 2 seeds),
            # so a round 3-from-the-final with only 2 matches is a
            # barrage, not a "quarter-final" the way URC's real round
            # 3-from-the-final (4 matches/8 teams) actually is.
            rounds_from_final = len(playoff_rounds) - round_idx
            round_size = len(pairs)
            if rounds_from_final == 1:
                stage = "Final"
            elif rounds_from_final == 2 and round_size == 2:
                stage = "Semi-final"
            elif round_size == 4:
                stage = "Quarter-final"
            elif round_size == 8:
                stage = "Round of 16"
            elif round_size == 2:
                stage = "Barrage"
            else:
                stage = f"Playoff round {round_idx + 1}"
            # Set BEFORE playing this round's matches (not after), the
            # same way World Cup knockout rounds do it (see
            # `self.current_stage = fxs[0].stage` elsewhere in this
            # file) - this is what the live/paused match screen reads,
            # so without it every playoff match kept showing the
            # regular-season league name instead of "Semi-final"/
            # "Final"/etc.
            self.current_stage = stage

            round_results: List[MatchResult] = []
            for home, away in pairs:
                if playoff_fixture_counter < len(preloaded_playoff_results):
                    result = preloaded_playoff_results[playoff_fixture_counter]
                else:
                    global_idx = regular_count + playoff_fixture_counter
                    result = self._play(
                        home, away, seed=None if seed is None else seed + global_idx,
                        home_advantage_for=home, decide_winner=True,
                    )
                    results.append(result)
                round_results.append(result)
                playoff_fixture_counter += 1

            fxs = [Fixture(home=h, away=a, round_no=round_idx, stage=stage) for h, a in pairs]
            bracket.append(BracketRound(stage=stage, fixtures=fxs, results=round_results))
            carried = [
                r.winner.name if r.winner else h for (h, _a), r in zip(pairs, round_results)
            ]
            if round_idx == len(playoff_rounds) - 1 and len(round_results) == 1:
                champion = round_results[0].winner.name if round_results[0].winner else None
    self.current_bracket = bracket

    name = f"{LEAGUE_DISPLAY_NAMES.get(league_key, league_key.replace('_', ' ').title())} {season} (real fixtures, simulated)"
    return attach_tournament_awards(TournamentReport(
        name=name, standings=standings, pools=(pool_standings if real_pools else None),
        results=results, bracket=bracket, champion=champion,
        qualification_report=qualification_report,
    ))
