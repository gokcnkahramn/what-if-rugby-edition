"""Season mode: chain every real tournament a given nation actually played
in a given real calendar year into one continuous run, with
injuries/suspensions/condition (`TournamentAvailability`) and team rankings
(`TeamRankingTracker`) carried over BETWEEN tournaments instead of reset
fresh for each one - the thing `Tournament`/`CustomTournament`'s
`availability=`/`rankings=` constructor params (see `tournament.py`) exist
to make possible.

13b reworks this from v1's synchronous, fully-auto-simmed-only
`play_next_block` (called once per HTTP request, no user control at all)
into the same background-thread pause/resume mechanism `webapp.py`'s
`TournamentSession`/`_run_tournament_session` already use for interactive
Tournament mode: one `SeasonSession` owns a `threading.Event` pair and runs
its WHOLE season (every block, chained automatically) on a single
background thread, pausing only when the session's own `my_team` has a
fixture - every other, AI-controlled nation auto-drafts and auto-sims
unattended, exactly like Tournament mode's non-`my_team` fixtures do today.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from ..data.clubs import CLUB_POOLS
from ..data.sources.club_pool_builder import DEFAULT_SEASON as CLUB_DEFAULT_SEASON
from ..data.sources.club_registry import CLUBS_BY_CODE, EUROPEAN_CUP_KEYS, LEAGUE_DISPLAY_NAMES
from ..data.sources.historical_rwc import AVAILABLE_RWC_YEARS, get_rwc_year_data
from ..data.sources.pool_builder import ALL_TEAM_IDS, NATION_DISPLAY, build_season_pool
from ..engine.match_engine import MatchResult
from ..models.player import Player
from .availability import TournamentAvailability
from .rankings import TeamRankingTracker
from .real_fixtures import TOURNAMENTS, load_real_club_fixtures, load_real_fixtures
from .transfers import MID_SEASON_FRACTION
from .tournament import Tournament, TournamentReport


@dataclass
class SeasonFixtureBlock:
    kind: str  # "real" | "historical_world_cup" | "real_club"
    key: str  # e.g. "six_nations", the RWC year as a string, or a club league key
    display_name: str
    team_names: List[str]  # every real union/club display name involved in this block


def _real_block_for(tournament_key: str, year: int) -> Optional[SeasonFixtureBlock]:
    """Builds this tournament's block for `year` from whatever real fixture
    data exists, regardless of which union the season itself belongs to -
    a season no longer only includes blocks its own nation actually played
    in; every real tournament with any data for `year` is simulated in
    full, feeding `TeamRankingTracker` for every union involved (see
    module docstring)."""
    fixtures = load_real_fixtures(tournament_key, season=str(year))
    if not fixtures:
        return None
    team_names = sorted({f.home for f in fixtures} | {f.away for f in fixtures})
    template = TOURNAMENTS[tournament_key]
    return SeasonFixtureBlock(
        kind="real", key=tournament_key,
        display_name=f"{template.name} {year}", team_names=team_names,
    )


def _world_cup_block_for(year: int) -> Optional[SeasonFixtureBlock]:
    if year not in AVAILABLE_RWC_YEARS:
        return None
    pools, _squads = get_rwc_year_data(year)
    team_names = sorted({name for pool in pools.values() for name in pool})
    return SeasonFixtureBlock(
        kind="historical_world_cup", key=str(year),
        display_name=f"{year} Rugby World Cup", team_names=team_names,
    )


def SeasonPlan(nation_code: str, year: int) -> List[SeasonFixtureBlock]:
    """Every real tournament block with ANY real fixture data for `year` -
    not just the ones `nation_code`'s own union happened to play in. Every
    other union's real matches that year are still fully simulated (through
    the same `Tournament`/`MatchEngine` machinery) so the shared
    `TeamRankingTracker` moves for everyone, exactly like Tournament mode's
    non-`my_team` fixtures already do - `nation_code` only determines which
    union is this session's `my_team` (passed separately so ITS fixtures
    pause for live play elsewhere in `webapp.py`); it does NOT filter which
    blocks are included. A union with no real fixture data at all that year
    still gets every available block, just with no fixture ever pausing it
    - a legitimate outcome, not an error (see module docstring/Ask 1).
    Blocks are returned in a fixed, real calendar order (Six Nations in
    Jan-Mar, Rugby Championship in Aug-Oct, World Cup in Sep-Oct of a World
    Cup year, Autumn Nations Series in Nov) - never an arbitrary dict
    order."""
    if nation_code not in ALL_TEAM_IDS:
        raise ValueError(f"Unknown union short code: {nation_code}")

    blocks: List[SeasonFixtureBlock] = []
    six_nations = _real_block_for("six_nations", year)
    if six_nations:
        blocks.append(six_nations)
    # Rugby Europe Championship sits in the same Jan-Mar window as Six
    # Nations (see `real_fixtures.py`), so it's placed right alongside it.
    rugby_europe_championship = _real_block_for("rugby_europe_championship", year)
    if rugby_europe_championship:
        blocks.append(rugby_europe_championship)
    rugby_championship = _real_block_for("rugby_championship", year)
    if rugby_championship:
        blocks.append(rugby_championship)
    # Pacific Nations Cup (Tier 2 coverage - see real_fixtures.py) sits in
    # the same Aug-Sep window as the Rugby Championship, so it's placed
    # right after it, before the (Sep-Oct) World Cup slot.
    pacific_nations_cup = _real_block_for("pacific_nations_cup", year)
    if pacific_nations_cup:
        blocks.append(pacific_nations_cup)
    world_cup = _world_cup_block_for(year)
    if world_cup:
        blocks.append(world_cup)
    # Nations Championship (new in 2026) spans BOTH a July window and a
    # November window, so it logically sits after the Rugby Championship's
    # Aug-Oct window (its July round comes before that, but its November
    # round/finals weekend is the dominant, latest part of its calendar
    # footprint) and alongside the old Autumn Nations Series slot.
    #
    # CORRECTED (was previously assumed, now confirmed wrong by live data):
    # this project deliberately reuses the "nations_championship" TEMPLATE's
    # team-set+month heuristic (`real_fixtures.TOURNAMENTS["nations_championship"]`,
    # months {"07","11"}) to also recover pre-2026 years' real July tours +
    # November internationals under this same name/grouping, NOT just the
    # real 2026+ competition - that's intentional, not a mislabel. But this
    # means its November portion is a real SUPERSET of
    # "autumn_nations_series" (months {"11"} only) for every year checked
    # (2022-2025): confirmed live, 2024's 19 real Autumn Nations Series
    # fixtures are ALL also present among nations_championship's 29. Adding
    # BOTH blocks for the same year was therefore double-simulating every
    # one of those November matches (rankings/injuries/availability counted
    # twice) - fixed by only falling back to "autumn_nations_series" when
    # "nations_championship" found no real data at all for that year (true
    # for no year this dataset actually covers, but kept as an honest
    # fallback rather than assuming the superset relationship always holds).
    nations_championship = _real_block_for("nations_championship", year)
    if nations_championship:
        blocks.append(nations_championship)
    else:
        autumn_nations = _real_block_for("autumn_nations_series", year)
        if autumn_nations:
            blocks.append(autumn_nations)
    # Standalone bilateral Test matches that don't belong to any named
    # competition above (a mid-year tour Test, a standalone series, or a
    # Test tied to a bigger tour that explicitly isn't a named competition
    # round - see `real_fixtures.load_international_test_matches`'s own
    # docstring) still move real unions' `TeamRankingTracker` ratings in
    # real life, so this block is included last whenever a year has any.
    international_tests = _real_block_for("international_test_matches", year)
    if international_tests:
        blocks.append(international_tests)
    return blocks


def _club_block_for(league_key: str, year: int) -> Optional[SeasonFixtureBlock]:
    """A club's "season" (per the agreed scope) is a single block: that
    club's own league's real fixture replay for `year` - no cross-
    competition chaining the way a nation's `SeasonPlan` has, since none of
    these 4 leagues' clubs play a second real competition in this project's
    current scope (see `club_registry.py`/the approved plan's "explicitly
    out of scope" section)."""
    fixtures = load_real_club_fixtures(league_key, season=str(year))
    if not fixtures:
        return None
    team_names = sorted({f.home for f in fixtures} | {f.away for f in fixtures})
    return SeasonFixtureBlock(
        kind="real_club", key=league_key,
        display_name=f"{LEAGUE_DISPLAY_NAMES.get(league_key, league_key)} {year}",
        team_names=team_names,
    )


def ClubSeasonPlan(club_code: str, year: int) -> List[SeasonFixtureBlock]:
    """A club's season: its own domestic league's real fixture replay for
    `year` (see `_club_block_for`), PLUS the European Champions Cup and/or
    Challenge Cup block for `year` - but only when this club actually has
    real fixture rows in that cup's own competition_id for `year` (checked
    empirically via `block.team_names`, never assumed from league standing
    - a club's real European cup qualification depends on the PREVIOUS
    season's domestic finish, which this project has no committed table
    for, so "did they really play in it" is answered by the real fixture
    data itself, not predicted). Returns an empty list (not an error) if
    even the domestic league has no real fixture data for `year` - same
    "legitimate outcome, not an error" convention `SeasonPlan` uses."""
    if club_code not in CLUBS_BY_CODE:
        raise ValueError(f"Unknown club code: {club_code}")
    entry = CLUBS_BY_CODE[club_code]
    blocks: List[SeasonFixtureBlock] = []
    domestic = _club_block_for(entry.league, year)
    if domestic:
        blocks.append(domestic)
    for cup_key in EUROPEAN_CUP_KEYS:
        cup_block = _club_block_for(cup_key, year)
        if cup_block and entry.name in cup_block.team_names:
            blocks.append(cup_block)
    return blocks


def club_squad_for_team(team_name: str, league_key: str, year: int) -> List[Player]:
    """Plain real-stat roster for any non-`my_team` club in a club season
    block - the club equivalent of `squad_for_team`. Searches the WHOLE
    registry, not just `CLUBS_BY_LEAGUE[league_key]` - a European cup block
    (`league_key` == "champions_cup"/"challenge_cup") has real participants
    from several different domestic leagues at once, not just one."""
    code = next((c.code for c in CLUBS_BY_CODE.values() if c.name == team_name), None)
    if code is None:
        return []
    try:
        return CLUB_POOLS[code](season=str(year))
    except TypeError:
        return CLUB_POOLS[code]()


def squad_for_team(team_name: str, year: int) -> List[Player]:
    """Plain (capped-only) roster for any non-`my_team` union in a season
    block - same lookup `webapp.py`'s old `_season_squad_for` used, moved
    here so both the background-thread runner and webapp.py can share it."""
    code = next((c for c, (_, _, nation) in ALL_TEAM_IDS.items() if nation == team_name), None)
    if code is None:
        return []
    return build_season_pool(code, year)


@dataclass
class SeasonSession:
    """Same dataclass-of-live-state shape convention as webapp.py's own
    `TournamentSession` (13b) - owns the ONE shared `TournamentAvailability`
    and `TeamRankingTracker` for the whole season (passed into every
    block's `Tournament`), the ordered list of per-block reports/results,
    AND (new in 13b) the same threading.Event pause/resume pair + live-
    match bookkeeping `TournamentSession` uses, so an interactive
    `my_team` fixture anywhere in the season can pause this session's
    background thread exactly like a `my_team` fixture pauses a
    Tournament-mode session."""
    nation_code: str  # a union short code, or (when team_kind == "club") a club code
    year: int
    blocks: List[SeasonFixtureBlock]
    team_kind: str = "nation"  # "nation" | "club"
    my_team: Optional[str] = None
    pool: List[Player] = field(default_factory=list)
    # 12d: real club players carrying this union's flag on Wikipedia but
    # never capped internationally there - kept as a SEPARATE list from
    # `pool` (never silently merged) so provenance stays visible. In 13b
    # this is the "extra" portion of `my_team`'s widest draft pool.
    uncapped_pool: List[Player] = field(default_factory=list)
    availability: TournamentAvailability = field(default_factory=TournamentAvailability)
    rankings: TeamRankingTracker = field(default_factory=TeamRankingTracker)
    current_block_index: int = 0
    block_reports: List[TournamentReport] = field(default_factory=list)
    all_results: List[MatchResult] = field(default_factory=list)  # flattened across blocks

    # -- threading state (13b, mirrors webapp.TournamentSession) --------
    state_changed: threading.Event = field(default_factory=threading.Event)
    resume_event: threading.Event = field(default_factory=threading.Event)
    status: str = "running"  # "running" | "paused" | "finished" | "error"
    live_session_id: Optional[str] = None
    home_name: Optional[str] = None
    away_name: Optional[str] = None
    pending_result: Optional[MatchResult] = None
    # Phase 2 of the global engine switch (mirrors `api_tournament.TournamentSession`'s
    # own identically-named fields) - "old" | "spatial", plus the two bits
    # of per-pause context the spatial branch needs at resume time that the
    # old engine's own `LiveMatch`/`result` already carry themselves.
    engine: str = "old"
    pending_home_advantage_for: Optional[str] = None
    pending_decide_winner: bool = False
    error: Optional[str] = None
    thread: Optional[threading.Thread] = None
    # Live progress of whichever block is currently running (same shape
    # `_tournament_progress_json` builds off a `Tournament` instance).
    progress: Optional[dict] = None
    current_block_report: Optional[TournamentReport] = None

    # -- club transfer window (Phase 1: summer window) ------------------
    # `roster_overrides`: team display name -> squad, set by the summer
    # transfer window BEFORE the season thread starts. `run_season`/
    # `_run_season_session` check this first for a team, falling back to
    # the normal fresh `club_squad_for_team`/`squad_for_team` pool fetch -
    # this is how a transfer actually changes who plays for whom this
    # season, without touching the block-run/pause-resume machinery at all.
    roster_overrides: Dict[str, List[Player]] = field(default_factory=dict)
    # Rendered by the Season sidebar's "Transfers" tab - each entry is a
    # `transfers.TransferOffer` turned into a plain dict (see webapp.py).
    transfer_log: List[dict] = field(default_factory=list)

    # -- Phase 2: mid-season "medical joker" window ----------------------
    # Set by the `mid_season_hook` (see `run_season`) right before it
    # blocks the background thread - `status` becomes "transfer_window"
    # while this is non-None, mirroring how "paused" + `pending_result`
    # works for a live match pause point.
    pending_transfer_window: Optional[dict] = None
    pending_joker_signing: Optional[dict] = None  # set by the resolve endpoint, consumed by the hook

    @property
    def finished(self) -> bool:
        return self.current_block_index >= len(self.blocks)


def run_season(
    session: SeasonSession,
    squads_by_team_by_block: Dict[int, Dict[str, List[Player]]],
    pause_hook: Callable,
    on_match_played: Callable,
    progress_hook: Callable,
    seed: Optional[int] = None,
    mid_season_hook_factory: Optional[Callable[[SeasonFixtureBlock, Dict[str, List[Player]]], Optional[Callable[[], None]]]] = None,
    start_block_index: int = 0,
    start_block_skip_n: int = 0,
    start_block_preloaded: Optional[List] = None,
) -> None:
    """Background-thread entry point (mirrors `webapp._run_tournament_session`
    shape exactly, just looping over every block in `session.blocks`
    instead of running a single tournament): for each block, builds that
    block's own `Tournament(squads=..., my_team=session.my_team,
    pause_hook=..., on_match_played=..., rankings=session.rankings,
    availability=session.availability)`, runs the right `run_real`/
    `run_historical_world_cup` method, appends the report, advances
    `current_block_index`, and - the one real adaptation vs. the single-
    tournament version - CONTINUES straight into the next block without
    returning control to the caller, since nothing needs to happen between
    blocks except moving on; the caller only gets control back when
    `pause_hook` blocks it (a `my_team` fixture) or the whole season ends.
    `squads_by_team_by_block[i]` must already cover every name in
    `session.blocks[i].team_names` - the caller (webapp.py) builds these
    up front, using `session.pool`/`session.uncapped_pool` (already merged
    into the widest pool by the caller) for `session.my_team` and plain
    `squad_for_team` for every other name.

    `start_block_index`/`start_block_skip_n`/`start_block_preloaded`
    (server-restart checkpoint recovery, club mode only - see
    `webapp._load_season_checkpoints`): resumes a season whose process was
    killed mid-block. Every block before `start_block_index` is skipped
    entirely (already fully simulated and recorded before the restart);
    `start_block_index` itself resumes from fixture `start_block_skip_n`
    onward (its own already-played `MatchResult`s, `start_block_preloaded`,
    are fed back in rather than re-simulated - only `real_club` blocks
    support this, since that's the only kind a club season ever has)."""
    try:
        for i, block in enumerate(session.blocks):
            if i < start_block_index:
                continue
            squads = squads_by_team_by_block[i]
            t = Tournament(
                squads=squads, my_team=session.my_team, pause_hook=pause_hook,
                on_match_played=on_match_played, rankings=session.rankings,
                availability=session.availability,
            )
            progress_hook(t)
            skip_n = start_block_skip_n if i == start_block_index else 0
            preloaded = start_block_preloaded if i == start_block_index else None
            if block.kind == "real":
                if block.key == "nations_championship":
                    report = t.run_nations_championship(int(session.year), seed=seed)
                elif block.key == "rugby_europe_championship":
                    report = t.run_rugby_europe_championship(str(session.year), seed=seed)
                elif block.key == "pacific_nations_cup":
                    report = t.run_pacific_nations_cup(str(session.year), seed=seed)
                else:
                    report = t.run_real(block.key, season=str(session.year), seed=seed)
            elif block.kind == "historical_world_cup":
                report = t.run_historical_world_cup(int(block.key), seed=seed)
            elif block.kind == "real_club":
                mid_season_hook = mid_season_hook_factory(block, squads) if mid_season_hook_factory else None
                report = t.run_real_club(
                    block.key, season=str(session.year), seed=seed,
                    mid_season_fraction=MID_SEASON_FRACTION if mid_season_hook is not None else None,
                    mid_season_hook=mid_season_hook,
                    skip_first_n=skip_n, preloaded_results=preloaded,
                )
            else:
                raise ValueError(f"Unknown season block kind: {block.kind}")

            session.block_reports.append(report)
            session.current_block_report = report
            session.all_results.extend(report.results[skip_n:] if skip_n else report.results)
            session.current_block_index = i + 1
        session.status = "finished"
    except ValueError as e:
        session.error = str(e)
        session.status = "error"
    except Exception as e:  # pragma: no cover - defensive, surfaces instead of hanging the request
        session.error = f"unexpected error: {e}"
        session.status = "error"
    finally:
        session.state_changed.set()
