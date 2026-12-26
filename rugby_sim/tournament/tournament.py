"""Orchestrates a tournament: drives `MatchEngine` over a fixture list
(real or synthetic) and accumulates a `Standings` table.

Two usage modes:
- `Tournament(teams).run_real("six_nations", season="2026")` - replays the
  actual fixture list for a named real competition (see `real_fixtures.py`).
- `Tournament(teams).run_round_robin()` / `.run_pool_and_knockout()` - a
  synthetic fixture list for a fully custom tournament (see `fixtures.py`).

`teams` maps a fixture-side name (e.g. "England", or a user's own team code)
to the `Team` the user has drafted a lineup for - the orchestrator never
builds lineups itself, same philosophy as the rest of the project.

This file holds the `Tournament` class's own core machinery (state,
`_play`, the two fully-synthetic formats, and the generic real-fixture
replay `run_real`) plus one thin dispatch method per *other* real
competition - each of those simply forwards to a plain function living in a
sibling module, since several of those formats (particularly the European
club cups and the Rugby World Cup) have enough of their own real-format
rules to be a substantial, self-contained block of logic in their own
right:
- `club_leagues.run_real_club` - domestic club leagues + European cups.
- `international_cups.run_nations_championship`/
  `run_rugby_europe_championship`/`run_pacific_nations_cup` - the real
  "pool stage + OUR OWN generated finals weekend" cups.
- `world_cup_runner.run_world_cup_2027`/`run_historical_world_cup` - the
  Rugby World Cup (2027 draw + every historical professional-era edition).
- `historical_replays.run_historical_six_nations`/
  `run_historical_rugby_championship` - historical squads replays.
- `pool_seeding.py` - pool-qualification helpers shared by several of the
  above (`_detect_two_pools`, `_european_cup_tiered_seeding`).
- `report.py` - the shared `TournamentReport`/`BracketRound` result shape
  (re-exported below for backward compatibility - every external import of
  `TournamentReport` from this module keeps working unchanged).

Every dispatch method below just calls `some_module.some_function(self, ...)`
- the function bodies are the exact same code that used to live directly in
this class, operating on this exact same `Tournament` instance (`self.teams`,
`self._play`, `self.current_stage`, etc.), just physically relocated so this
file stays a manageable size."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from ..data.sources.auto_draft import auto_draft_team
from ..data.sources.club_strength import club_legacy_rating
from ..engine.match_engine import MatchEngine, MatchResult
from ..models.player import Player
from ..models.team import Lineup, Team
from . import club_leagues, historical_replays, international_cups, world_cup_runner
from .availability import TournamentAvailability
from .fixtures import Fixture, knockout_bracket, next_knockout_round, pool_stage, round_robin
from .rankings import TeamRankingTracker, blended_national_rating
from .real_fixtures import RealFixture, _group_fixtures_into_rounds, load_real_fixtures
from .report import BracketRound, TournamentReport  # noqa: F401 (re-exported)
from .standings import Standings
from .tournament_stats import attach_tournament_awards


class Tournament:
    """`teams` maps a fixture-side name to a fixed `Team` (one drafted
    lineup, reused for every match it plays - the original, simpler mode).

    `squads`, if given, maps a fixture-side name to its full player *pool*
    instead - that team gets a **fresh auto-drafted lineup before every
    single match**, built from whichever of its pool players aren't
    currently sidelined by an in-match injury or red card from an earlier
    match in this same tournament (see `availability.py`). This is the
    realistic alternative to one fixed lineup for the whole competition:
    a squad, not a single starting XV, the way a real tournament actually
    works. A name can be in `teams` or `squads`, never both."""

    def __init__(
        self, teams: Optional[Dict[str, Team]] = None, squads: Optional[Dict[str, List[Player]]] = None,
        my_team: Optional[str] = None, pause_hook=None, on_match_played=None,
        rankings: Optional[TeamRankingTracker] = None, is_world_cup: bool = False,
        availability: Optional[TournamentAvailability] = None, historical: bool = False,
        club_code_by_name: Optional[Dict[str, str]] = None,
    ):
        """`my_team`/`pause_hook` support an interactive tournament: when a
        fixture involves `my_team`, instead of auto-simulating it with
        `MatchEngine(...).run()`, `_play` calls
        `pause_hook(home_name, away_name, home_team, away_team, seed) -> MatchResult`
        - the caller (the web layer) is expected to run that match through
        the pausable `MatchEngine.start()/advance_to()/finish()` flow (the
        same one the single-match "live match" UI uses) and block until the
        user has played it through, then hand back the finished
        `MatchResult`. Every other fixture (not involving `my_team`) is
        still fully auto-simmed exactly as before - `pause_hook` is never
        called for those.

        `on_match_played(home_name, away_name, result)`, if given, is called
        once for *every* fixture right after it's resolved (auto-simmed or
        played through `pause_hook`) - this is how the web layer builds a
        running "results so far" feed for an interactive tournament, since
        the rest of this class otherwise only hands back one final
        `TournamentReport` at the very end."""
        self.teams = teams or {}
        self.squads = squads or {}
        # Accepts an existing TournamentAvailability so Season mode (see
        # `season.py`) can share injury/suspension/rest-condition state
        # across tournament boundaries within a season, defaults to a
        # fresh one otherwise - same convention as `rankings` below.
        self.availability = availability if availability is not None else TournamentAvailability()
        self._pending_condition: Dict[str, Dict[int, float]] = {}
        self.my_team = my_team
        self.pause_hook = pause_hook
        self.on_match_played = on_match_played
        # Team-rankings tracker (12a/12b) - accepts an existing tracker so
        # Season mode can pass one through across tournament boundaries
        # (see `season.py`), defaults to a fresh one otherwise, mirroring
        # `self.availability` above. `is_world_cup` is only ever set True
        # by `run_world_cup_2027`/`run_historical_world_cup` (see those
        # methods) - it doubles each match's ranking swing, matching the
        # real World Rugby rule. `historical=True` (only when no `rankings`
        # was explicitly handed in - an explicit one, e.g. Season mode's
        # shared tracker, is always respected as-is) starts every team
        # LEVEL instead of from the current-day real snapshot - see
        # `rankings.HISTORICAL_NEUTRAL_RATING` for why a real seed would be
        # dishonest for a historical replay.
        self.rankings = rankings if rankings is not None else TeamRankingTracker(use_real_seed=not historical)
        self.is_world_cup = is_world_cup
        # Fixture-side name -> real club registry code, only ever set by
        # `run_real_club` - tells `_play` which fixtures are club matches
        # so it can use `club_strength.club_legacy_rating` (squad power +
        # %capped internationals + European Cup record) instead of the
        # nation-only `rankings`/squad-quality blend below.
        self.club_code_by_name = club_code_by_name
        # Live progress, updated as the tournament runs (not just at the
        # end) - the web layer reads these after every `on_match_played`
        # call to show a current standings table / knockout stage while an
        # interactive tournament is still in progress. `current_standings`/
        # `current_pools` are the *same* `Standings` object(s) each run_*
        # method keeps mutating in place, so reading them mid-tournament
        # always reflects every match played so far; `current_bracket` is
        # likewise the same list each knockout round gets appended to.
        self.current_stage: Optional[str] = None
        self.current_standings: Optional[Standings] = None
        self.current_pools: Optional[Dict[str, Standings]] = None
        self.current_bracket: List[BracketRound] = []

    def known_names(self) -> set:
        return set(self.teams) | set(self.squads)

    def _team(self, name: str) -> Team:
        if name not in self.teams:
            raise ValueError(
                f"No Team registered for '{name}' - pass it in the `teams` dict "
                f"given to Tournament(...)."
            )
        return self.teams[name]

    def _resolve_team_for_match(self, name: str) -> Team:
        if name in self.squads:
            full_squad = self.squads[name]
            pool = self.availability.filter_available(name, full_squad)
            if not pool:
                raise ValueError(
                    f"No available players left for '{name}' this match - "
                    f"everyone in their pool is currently sidelined."
                )
            if len(pool) < 15:
                # A squad with no real depth margin (e.g. exactly 15
                # players, no bench to speak of - confirmed this happens
                # for real, thin-pool unions) can have its available count
                # drop below 15 after enough accumulated injuries/
                # suspensions over a long tournament. `auto_draft_lineup`
                # fills positions in a fixed order and simply stops once
                # it runs out of candidates, silently leaving whichever
                # position came last unfilled - which `MatchEngine.start()`
                # only catches later, as a confusing "lineup invalid"
                # crash. Same last-resort "play a sidelined player rather
                # than leave the slot empty" convention the `teams=` mode
                # fallback below already uses - here it's simpler to just
                # top the pool back up to a full 15 with sidelined squad
                # members (order doesn't matter much: this only ever
                # activates in an already-degenerate, rare scenario).
                sidelined = [p for p in full_squad if p not in pool]
                pool = pool + sidelined[: 15 - len(pool)]
            # Condition reflects THIS team's rest since its own last match
            # (see `availability.starting_condition`) - it also discounts
            # who the greedy auto-draft picks (a tired starter can lose a
            # close call to a fresher squad player), not just the resulting
            # match's stamina starting point.
            condition = self.availability.starting_condition(name, pool)
            team = auto_draft_team(name, pool, short_code=name[:3].upper(), condition=condition)
            selected_ids = {id(slot.player) for slot in team.lineup.starters.values()}
            selected_ids |= {id(p) for p in team.lineup.bench}
            self.availability.mark_squad(name, selected_ids)
            self._pending_condition[name] = condition
            return team

        # `teams=` mode (fixed lineup reused for the whole tournament): the
        # lineup itself never changes, but the SAME rest-penalty condition
        # bookkeeping still applies to whoever's actually in it - a fixed
        # squad's players should still show up more tired as a tournament's
        # fixtures pile up, not just squads-mode's fresh-draft-every-match
        # players.
        team = self._team(name)
        full_pool = [slot.player for slot in team.lineup.starters.values()] + list(team.lineup.bench)
        available_ids = {id(p) for p in self.availability.filter_available(name, full_pool)}

        sidelined_starters = {
            pos: slot for pos, slot in team.lineup.starters.items()
            if id(slot.player) not in available_ids
        }
        if sidelined_starters:
            # A fixed lineup still has to respect injury/red-card sidelining
            # (previously only squads= mode did, via auto_draft_lineup's
            # `filter_available` pool - a genuine gap: a suspended/injured
            # player in `teams=` mode would otherwise keep starting every
            # match regardless). There's no fresh pool to re-draft from here
            # (the lineup is fixed), so instead swap each sidelined starter
            # for the best-fitting AVAILABLE bench player at that slot - the
            # same "bring on the best cover" idea `MatchEngine.apply_substitution`
            # uses mid-match. If no eligible bench player is left (everyone
            # who could cover is also sidelined), the sidelined player plays
            # anyway rather than leaving the slot empty - the same last-resort
            # choice `MatchEngine._apply_injury` makes when a team has no
            # cover left mid-match. This only affects THIS match's working
            # lineup; `team.lineup` itself (the original, fixed roster) is
            # never mutated, so the next match re-evaluates from scratch.
            new_lineup = Lineup()
            used_ids: set = set()
            # Excludes a bench replacement by NAME too, not just object
            # identity - same real-person-named-twice bug class fixed
            # elsewhere (`auto_draft_lineup`, `/api/team`, `TeamBuilder`,
            # see "twin-position duplicates" in the data pipeline): a real
            # player mapped to a twin-position pair (e.g. left/right wing)
            # exists in a pool as two distinct `Player` objects sharing one
            # name, so an id-only exclusion here could happily bench-swap
            # in that SAME real person's other copy for a different slot,
            # fielding one real person twice. Seeded with the names of
            # every starter who kept their own place (not sidelined).
            used_names: set = {
                slot.player.name for slot in team.lineup.starters.values()
                if id(slot.player) in available_ids
            }
            bench_pool = [p for p in team.lineup.bench if id(p) in available_ids]
            for pos, slot in team.lineup.starters.items():
                if id(slot.player) in available_ids:
                    new_lineup.set_starter(pos, slot.player)
                    continue
                candidates = [p for p in bench_pool if id(p) not in used_ids and p.name not in used_names]
                if candidates:
                    replacement = max(candidates, key=lambda p: p.rating_at(pos))
                    used_ids.add(id(replacement))
                    used_names.add(replacement.name)
                    new_lineup.set_starter(pos, replacement)
                else:
                    new_lineup.set_starter(pos, slot.player)  # no cover left - play them anyway
                    used_names.add(slot.player.name)
            new_lineup.bench = [p for p in team.lineup.bench if id(p) not in used_ids]
            new_lineup.captain = (
                team.lineup.captain
                if team.lineup.captain is not None and id(team.lineup.captain) in available_ids
                else max(new_lineup.starters.values(), key=lambda s: s.player.attributes.leadership).player
            )
            team = Team(name=team.name, short_code=team.short_code, lineup=new_lineup)

        pool = [slot.player for slot in team.lineup.starters.values()] + list(team.lineup.bench)
        condition = self.availability.starting_condition(name, pool)
        selected_ids = {id(p) for p in pool}
        self.availability.mark_squad(name, selected_ids)
        self._pending_condition[name] = condition
        return team

    def _legacy_rating_for(self, name: str, team: Team) -> float:
        """The `MatchEngine.team_legacy_rating` value for one fixture side
        - a real club (`self.club_code_by_name` set for this name) gets
        `club_strength.club_legacy_rating`'s squad+%capped+European-Cup
        blend; everything else (a union, a historical XV, Legends, a
        user's own custom side) gets the real ranking snapshot blended
        with this match's own squad quality (`blended_national_rating`)."""
        club_code = (self.club_code_by_name or {}).get(name)
        if club_code is not None:
            return club_legacy_rating(club_code, team)
        return blended_national_rating(self.rankings.rating(name), team.lineup.squad_quality_score())

    def _play(
        self, home_name: str, away_name: str, seed: Optional[int],
        home_advantage_for: Optional[str] = None, decide_winner: bool = False,
    ) -> MatchResult:
        """`home_advantage_for`, if given, must equal `home_name` or
        `away_name` - whichever side genuinely has real home advantage for
        THIS fixture (see each `run_*` method's call site for how that's
        decided per competition). `None` (the default) means neutral - no
        real venue data exists/applies, so no side gets it. Only ever keyed
        to real fixture data, never to `self.my_team` - see `MatchEngine.
        __init__`'s `home_advantage` docstring for why that can't introduce
        a human/AI asymmetry.

        `decide_winner`, if True, means this specific fixture is a real
        single-elimination/must-have-a-winner knockout match (see
        `MatchEngine.__init__`'s `decide_winner` docstring for the real
        extra-time/sudden-death/kicking-competition procedure this
        triggers on a tie) - every `run_*` call site below passes this only
        for its own knockout-stage fixtures, never for a pool/round-robin
        fixture in the SAME competition (those stay draw-eligible, exactly
        like real rugby)."""
        home_team = self._resolve_team_for_match(home_name)
        away_team = self._resolve_team_for_match(away_name)
        # Team legacy/cohesion (match-engine-depth follow-up): each side's
        # REAL ranking rating from BEFORE this match is simulated (never
        # this match's own result - `record_result` below runs after this
        # point) - the same real "Team form" number this project already
        # tracks, now also feeding the engine's own small, bounded
        # cohesion effect (see `MatchEngine.team_legacy_rating`/
        # `_team_legacy_edge`). Auto-simmed fixtures only - a human-played
        # fixture goes through `pause_hook`'s own separate live-engine
        # construction in `webapp.py`, not wired in here.
        team_legacy_rating = {
            home_name: self._legacy_rating_for(home_name, home_team),
            away_name: self._legacy_rating_for(away_name, away_team),
        }
        # Combined starting-condition map (id(player) -> condition) for
        # whichever side(s) played a previous match recently enough to carry
        # a rest penalty - `_resolve_team_for_match` now populates this for
        # BOTH squads mode and teams mode (see its teams-mode branch above).
        initial_condition: Dict[int, float] = {}
        initial_condition.update(self._pending_condition.pop(home_name, {}))
        initial_condition.update(self._pending_condition.pop(away_name, {}))
        if self.pause_hook is not None and self.my_team is not None and self.my_team in (home_name, away_name):
            # Interactive (human-played) fixtures go through the web layer's
            # own pausable `MatchEngine` flow (see class docstring) rather
            # than a plain `.run()` call here. `decide_winner` IS threaded
            # through to that live engine (via the `pause_hook` closures in
            # webapp.py, which forward it into `_start_live_match`) so a
            # human-played knockout fixture gets the exact same real extra-
            # time/sudden-death/kicking-competition treatment as an auto-
            # simmed one - otherwise the bracket-progression code below,
            # which now assumes `result.winner` is never `None` for a
            # `decide_winner=True` fixture, would crash on a human-played
            # knockout tie instead of silently mis-resolving it.
            result = self.pause_hook(
                home_name, away_name, home_team, away_team, seed, initial_condition,
                decide_winner=decide_winner, home_advantage_for=home_advantage_for,
            )
        elif home_advantage_for == away_name:
            # The advantaged side is in the AWAY slot of this fixture (e.g.
            # a World Cup host nation drawn into the "away" position of an
            # otherwise-neutral, synthetic pool fixture) - `MatchEngine.
            # home_advantage` only ever nudges its own `self.home`, so swap
            # which Team object is passed in which slot, then swap the
            # result's home/away/score fields back so every downstream
            # consumer (Standings, rankings, on_match_played) still sees
            # `result.home.name == home_name` exactly as it always has.
            swapped = MatchEngine(
                away_team, home_team, seed=seed, initial_condition=initial_condition or None,
                home_advantage=True, decide_winner=decide_winner,
                team_legacy_rating=team_legacy_rating,
            ).run()
            swapped.home, swapped.away = home_team, away_team
            swapped.score_home, swapped.score_away = swapped.score_away, swapped.score_home
            if swapped.shootout_detail is not None:
                # `shootout_detail`'s "home"/"away" sub-dicts and
                # "first_kicker" were built relative to the swapped
                # engine's OWN home/away (away_team as its home, home_team
                # as its away) - flip them too, same reasoning as the
                # score swap just above. `shootout_winner` itself needs no
                # change - it's already a plain team NAME, not a home/away
                # label.
                detail = swapped.shootout_detail
                detail["home"], detail["away"] = detail["away"], detail["home"]
                detail["first_kicker"] = "away" if detail["first_kicker"] == "home" else "home"
            result = swapped
        else:
            result = MatchEngine(
                home_team, away_team, seed=seed, initial_condition=initial_condition or None,
                home_advantage=(home_advantage_for == home_name), decide_winner=decide_winner,
                team_legacy_rating=team_legacy_rating,
            ).run()
        self.availability.record_match(result)
        # Team strength/ranking system: `record_result`'s own return value
        # (the real per-match rating swing for each side) used to be
        # discarded here - it's a direct, real "performance vs expectation"
        # number (the swing IS `(actual_result - expected_result) * factor`
        # by construction, see `rankings.update_after_match`), the exact
        # statistic needed to explain WHY a match moved a team's rating the
        # way it did. Attached directly onto `result` (a plain extra
        # attribute, not a declared `MatchResult` field - keeps
        # `engine/match_engine.py` decoupled from the tournament-layer
        # ranking concept) so `webapp.py` can surface it per match without
        # changing this method's or `on_match_played`'s own signature.
        home_swing, away_swing = self.rankings.record_result(
            home_name, away_name, result.score_home, result.score_away, is_world_cup=self.is_world_cup,
        )
        result.rating_swing_home = round(home_swing, 1)
        result.rating_swing_away = round(away_swing, 1)
        if self.on_match_played is not None:
            self.on_match_played(home_name, away_name, result)
        return result

    # -- synthetic formats --------------------------------------------
    def run_round_robin(self, home_and_away: bool = False, seed: Optional[int] = None) -> TournamentReport:
        team_names = sorted(self.known_names())
        fixtures = round_robin(team_names, home_and_away=home_and_away)
        standings = Standings(team_names)
        total_rounds = max((f.round_no for f in fixtures), default=1)
        self.current_stage = "Round-robin"
        self.current_standings = standings
        results = []
        for i, fx in enumerate(fixtures):
            self.current_stage = f"Round-robin - Round {fx.round_no} of {total_rounds}"
            result = self._play(fx.home, fx.away, seed=None if seed is None else seed + i)
            standings.add_result(result)
            results.append(result)
        return attach_tournament_awards(TournamentReport(name="Round-robin", standings=standings, results=results))

    def run_pool_and_knockout(self, pool_count: int = 2, seed: Optional[int] = None) -> TournamentReport:
        team_names = sorted(self.known_names())
        pools, _ = pool_stage(team_names, pool_count=pool_count)
        named_pools = {f"Pool {i + 1}": p for i, p in enumerate(pools)}
        return self._run_named_pools_and_knockout(
            named_pools, name="Pool stage + knockout", qualifiers_per_pool=2, seed=seed,
        )

    def _run_named_pools_and_knockout(
        self, named_pools: Dict[str, List[str]], name: str,
        qualifiers_per_pool: int = 2, seed: Optional[int] = None,
        host_nation: Optional[str] = None,
    ) -> TournamentReport:
        """Shared by `run_pool_and_knockout` (auto-split pools) and
        `run_historical_world_cup` (real historical pool groupings) - plain
        top-N-per-pool-advance, standard bracket order. The 2027 World Cup's
        third-place-wildcard permutation table is a different, more
        complex rule (see `run_world_cup_2027`) that doesn't apply to any
        pre-2027 tournament, so it isn't reused here.

        `host_nation`, if given, is that World Cup edition's real host (see
        `world_cup_2027.HOST_NATION`) - every fixture (pool or knockout)
        involving them gets `home_advantage` for their side only; every
        other match stays neutral. `None` (the default, used by
        `run_pool_and_knockout`'s fully-custom/synthetic tournaments, which
        have no real host) means every match here stays neutral."""
        pool_standings = {pool_name: Standings(teams) for pool_name, teams in named_pools.items()}
        self.current_stage = "Pool stage"
        self.current_pools = pool_standings
        all_results: List[MatchResult] = []
        counter = 0
        for pool_name, teams in named_pools.items():
            pool_fixtures = round_robin(teams)
            # Was `max(len(teams) - 1, 1)` - correct for an EVEN pool size,
            # but `round_robin()` pads an ODD one (a real 2023 World Cup
            # pool is 5 teams) with a "BYE" and needs `len(teams)` rounds,
            # not `len(teams) - 1` (a team sits out exactly one round each,
            # so 5 teams need 5 matchdays to fit all 10 matches, not 4) -
            # user-reported, with a real 2023 replay: "Matchday 2 of 4"
            # showed up as a mislabeled/overrun denominator. Computed from
            # the real generated fixtures' own round numbers instead of
            # re-deriving the formula here, the same safe pattern
            # `run_round_robin` above already uses.
            pool_total_rounds = max((f.round_no for f in pool_fixtures), default=1)
            for fx in pool_fixtures:
                # `round_robin()` already numbers each fixture's real
                # round - surfaced here so the live/paused match screen
                # shows "Pool stage - Matchday N of M", not just "Pool
                # stage" for every single match regardless of progress.
                self.current_stage = f"Pool stage - Matchday {fx.round_no} of {pool_total_rounds}"
                adv = host_nation if host_nation in (fx.home, fx.away) else None
                result = self._play(
                    fx.home, fx.away, seed=None if seed is None else seed + counter,
                    home_advantage_for=adv,
                )
                counter += 1
                pool_standings[pool_name].add_result(result)
                all_results.append(result)

        qualifiers = []
        for standings in pool_standings.values():
            qualifiers.extend(row.team for row in standings.table()[:qualifiers_per_pool])

        bracket: List[BracketRound] = []
        self.current_bracket = bracket
        round_teams = qualifiers
        champion = None
        while len(round_teams) >= 2:
            fxs = knockout_bracket(round_teams) if not bracket else next_knockout_round(round_teams)
            self.current_stage = fxs[0].stage
            round_results = []
            for fx in fxs:
                adv = host_nation if host_nation in (fx.home, fx.away) else None
                # Knockout fixture - a genuine tie must never silently
                # default to the home side (see `MatchEngine.decide_winner`);
                # `result.winner` is now guaranteed non-None.
                result = self._play(
                    fx.home, fx.away, seed=None if seed is None else seed + counter,
                    home_advantage_for=adv, decide_winner=True,
                )
                counter += 1
                round_results.append(result)
                all_results.append(result)
            winners = [r.winner.name for r in round_results]
            bracket.append(BracketRound(stage=fxs[0].stage, fixtures=fxs, results=round_results))
            if len(winners) == 1:
                champion = winners[0]
                break
            round_teams = winners

        return attach_tournament_awards(TournamentReport(
            name=name, pools=pool_standings,
            results=all_results, bracket=bracket, champion=champion,
        ))

    # -- real-world replay ----------------------------------------------
    def run_real(self, tournament_key: str, season: str, seed: Optional[int] = None) -> TournamentReport:
        real_fixtures: List[RealFixture] = load_real_fixtures(tournament_key, season)
        if not real_fixtures:
            raise ValueError(
                f"No fixtures recovered for '{tournament_key}' in {season} - "
                f"the dataset may not cover that season/competition."
            )
        team_names = sorted({f.home for f in real_fixtures} | {f.away for f in real_fixtures})
        standings = Standings(team_names)
        display_name = tournament_key.replace("_", " ").title()
        # Which real round each fixture belongs to (a round-robin round is
        # spread across a real weekend, not one exact date - see
        # `_group_fixtures_into_rounds`), so the live/paused match screen
        # can show "Round 2 of 5" instead of just the competition's name for
        # every single match regardless of how far into it we are.
        rounds = _group_fixtures_into_rounds(real_fixtures)
        round_of_fixture: Dict[int, int] = {}
        for round_idx, rnd in enumerate(rounds):
            for fx in rnd:
                round_of_fixture[id(fx)] = round_idx + 1
        total_rounds = len(rounds)
        self.current_stage = display_name
        self.current_standings = standings
        results = []
        for i, fx in enumerate(real_fixtures):
            round_no = round_of_fixture.get(id(fx))
            self.current_stage = (
                f"{display_name} - Round {round_no} of {total_rounds}" if round_no else display_name
            )
            # Real fixture - `fx.home` is a genuine real-world home side
            # (see `real_fixtures.py`), so it gets the real, scoped
            # home_advantage (see `MatchEngine.__init__`).
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + i,
                home_advantage_for=fx.home,
            )
            standings.add_result(result)
            results.append(result)
        name = f"{tournament_key.replace('_', ' ').title()} {season} (real fixtures, simulated)"
        return attach_tournament_awards(TournamentReport(name=name, standings=standings, results=results))

    # -- domestic club league replay (Premiership/Top14/URC/Super Rugby) -
    # and the European cups (Champions Cup/Challenge Cup) - see
    # `club_leagues.run_real_club`'s own docstring.
    def run_real_club(self, league_key: str, season: str, seed: Optional[int] = None,
                       mid_season_fraction: Optional[float] = None,
                       mid_season_hook: Optional[Callable[[], None]] = None,
                       skip_first_n: int = 0,
                       preloaded_results: Optional[List[MatchResult]] = None) -> TournamentReport:
        return club_leagues.run_real_club(
            self, league_key, season, seed=seed,
            mid_season_fraction=mid_season_fraction, mid_season_hook=mid_season_hook,
            skip_first_n=skip_first_n, preloaded_results=preloaded_results,
        )

    # -- 2026 Nations Championship (real round-robin + generated finals) -
    # see `international_cups.run_nations_championship`'s own docstring.
    def run_nations_championship(self, year: int = 2026, seed: Optional[int] = None) -> TournamentReport:
        return international_cups.run_nations_championship(self, year=year, seed=seed)

    # -- Rugby Europe Championship (real 2-pool + cross-pool knockout) ----
    # see `international_cups.run_rugby_europe_championship`'s own docstring.
    def run_rugby_europe_championship(self, season: str, seed: Optional[int] = None) -> TournamentReport:
        return international_cups.run_rugby_europe_championship(self, season, seed=seed)

    # -- Pacific Nations Cup (real 2-pool-of-3 + cross-pool knockout) -----
    # see `international_cups.run_pacific_nations_cup`'s own docstring.
    def run_pacific_nations_cup(self, season: str, seed: Optional[int] = None) -> TournamentReport:
        return international_cups.run_pacific_nations_cup(self, season, seed=seed)

    # -- 2027 Rugby World Cup (real draw, no fixtures exist yet) ---------
    # see `world_cup_runner.run_world_cup_2027`'s own docstring.
    def run_world_cup_2027(self, fixture_mode: str = "specific", seed: Optional[int] = None) -> TournamentReport:
        return world_cup_runner.run_world_cup_2027(self, fixture_mode=fixture_mode, seed=seed)

    # -- historical Rugby World Cups (1995-2023, professional era) ------
    # see `world_cup_runner.run_historical_world_cup`'s own docstring.
    def run_historical_world_cup(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        return world_cup_runner.run_historical_world_cup(self, year, seed=seed)

    # -- historical Six Nations Championship (2009-2021) ----------------
    # see `historical_replays.run_historical_six_nations`'s own docstring.
    def run_historical_six_nations(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        return historical_replays.run_historical_six_nations(self, year, seed=seed)

    # -- historical Rugby Championship / Tri Nations (1996-2025) --------
    # see `historical_replays.run_historical_rugby_championship`'s own docstring.
    def run_historical_rugby_championship(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        return historical_replays.run_historical_rugby_championship(self, year, seed=seed)
