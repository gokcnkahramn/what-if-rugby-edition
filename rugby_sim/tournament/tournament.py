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
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from ..data.sources.auto_draft import auto_draft_team
from ..data.sources.club_registry import CLUBS_BY_CODE, LEAGUE_DISPLAY_NAMES
from ..data.sources.club_strength import club_legacy_rating
from ..data.sources.nations_championship_2026 import NORTH_POOL, SOUTH_POOL
from ..engine.match_engine import MatchEngine, MatchResult
from ..models.player import Player
from ..models.position import Position
from ..models.team import Lineup, Team
from .availability import TournamentAvailability
from .fixtures import Fixture, knockout_bracket, next_knockout_round, pool_stage, round_robin
from .rankings import TeamRankingTracker, blended_national_rating
from .real_fixtures import (
    RealFixture, load_real_club_fixtures, load_real_fixtures, split_regular_season_and_playoffs,
)
from .standings import Standings
from .tournament_stats import PlayerTournamentStats, TeamTournamentStats, attach_tournament_awards


@dataclass
class BracketRound:
    stage: str
    fixtures: List[Fixture]
    results: List[MatchResult] = field(default_factory=list)


@dataclass
class TournamentReport:
    name: str
    standings: Optional[Standings] = None
    results: List[MatchResult] = field(default_factory=list)
    pools: Optional[Dict[str, Standings]] = None
    bracket: List[BracketRound] = field(default_factory=list)
    champion: Optional[str] = None
    # Tournament-wide awards (see `tournament_stats.py`), filled in by
    # `attach_tournament_awards` at the end of every `run_*` method.
    team_stats: Dict[str, TeamTournamentStats] = field(default_factory=dict)
    player_stats_aggregate: Dict[tuple, PlayerTournamentStats] = field(default_factory=dict)
    team_of_tournament: Dict[Position, PlayerTournamentStats] = field(default_factory=dict)
    player_of_tournament: Optional[PlayerTournamentStats] = None
    # Only set by `run_nations_championship`: every finals-weekend match's
    # real decisive winner (Grand Final + the 5 placement matches), keyed
    # by stage name - see that method for why all 6 get `decide_winner=True`.
    finals_placements: Dict[str, str] = field(default_factory=dict)

    def print_report(self) -> None:
        print(f"\n=== {self.name} ===")
        for result in self.results:
            print(f"  {result.scoreline()}")
        if self.pools:
            for pool_name, standings in self.pools.items():
                print(f"\n-- {pool_name} --")
                standings.print_table()
        if self.standings:
            print()
            self.standings.print_table()
        for rnd in self.bracket:
            print(f"\n-- {rnd.stage} --")
            for r in rnd.results:
                print(f"  {r.scoreline()}")
        if self.champion:
            print(f"\nChampion: {self.champion}")
        if self.team_stats:
            print("\n-- Team tournament stats --")
            for s in self.team_stats.values():
                print(
                    f"  {s.team}: {s.played} played, {s.tries} tries, {s.penalty_goals} pens, "
                    f"{s.drop_goals} drop goals, {s.turnovers_won} turnovers won, "
                    f"{s.handling_errors} errors, {s.penalties_conceded} pens conceded, "
                    f"{s.yellow_cards} YC / {s.red_cards} RC, avg territory {s.avg_territory_pct}%, "
                    f"{s.injuries} injuries, {s.substitutions} subs"
                )
        if self.player_stats_aggregate:
            top_scorers = sorted(
                (s for s in self.player_stats_aggregate.values() if s.points > 0),
                key=lambda s: s.points, reverse=True,
            )[:10]
            if top_scorers:
                print("\n-- Tournament top scorers --")
                for s in top_scorers:
                    print(
                        f"  {s.player.name} ({s.team}): {s.points} pts "
                        f"({s.tries} tries, {s.conversions} conv, {s.penalty_goals} pens) "
                        f"over {s.matches_started} starts"
                    )
        if self.team_of_tournament:
            print("\n-- Team of the Tournament --")
            for position, s in self.team_of_tournament.items():
                print(f"  {position.value}: {s.player.name} ({s.team}) - avg {s.average_performance}")
        if self.player_of_tournament:
            s = self.player_of_tournament
            print(
                f"\nPlayer of the Tournament: {s.player.name} ({s.team}) - "
                f"avg performance {s.average_performance} over {s.matches_started} starts"
            )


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
                decide_winner=decide_winner,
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
        self.current_stage = "Round-robin"
        self.current_standings = standings
        results = []
        for i, fx in enumerate(fixtures):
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
            for fx in round_robin(teams):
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
        self.current_stage = tournament_key.replace("_", " ").title()
        self.current_standings = standings
        results = []
        for i, fx in enumerate(real_fixtures):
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
    def run_real_club(self, league_key: str, season: str, seed: Optional[int] = None,
                       mid_season_fraction: Optional[float] = None,
                       mid_season_hook: Optional[Callable[[], None]] = None,
                       skip_first_n: int = 0,
                       preloaded_results: Optional[List[MatchResult]] = None) -> TournamentReport:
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
        # league table, `>= regular_count` is a real knockout fixture
        # (same real pairing as actually happened, fresh engine result).
        regular_fixtures, playoff_rounds = split_regular_season_and_playoffs(real_fixtures)
        regular_count = len(regular_fixtures)
        playoff_round_of_position = [
            round_idx for round_idx, rnd in enumerate(playoff_rounds) for _ in rnd
        ]
        team_names = sorted({f.home for f in real_fixtures} | {f.away for f in real_fixtures})
        # Tells `_play`/`_legacy_rating_for` these fixture-side names are
        # real clubs, not unions - routes them to `club_strength.
        # club_legacy_rating` instead of the nation ranking/squad blend.
        self.club_code_by_name = {
            entry.name: code for code, entry in CLUBS_BY_CODE.items() if entry.name in team_names
        }
        standings = Standings(team_names)
        self.current_stage = league_key.replace("_", " ").title()
        self.current_standings = standings
        results = list(preloaded_results or [])
        playoff_round_results: List[List[MatchResult]] = [[] for _ in playoff_rounds]
        for idx, r in enumerate(results):
            if idx < regular_count:
                standings.add_result(r)
            else:
                playoff_round_results[playoff_round_of_position[idx - regular_count]].append(r)
        mid_index = int(len(real_fixtures) * mid_season_fraction) if mid_season_fraction is not None else None
        # A checkpoint restore never re-asks a mid-season window that had
        # already fired (or was already due) before the restart - the safe
        # default is "don't surprise the user with a duplicate pause",
        # never fire it twice for the same season.
        hook_fired = mid_season_hook is None or (mid_index is not None and skip_first_n > mid_index)
        for i, fx in enumerate(real_fixtures):
            if i < skip_first_n:
                continue
            if not hook_fired and mid_index is not None and i == mid_index:
                hook_fired = True
                mid_season_hook()
            is_playoff = i >= regular_count
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + i,
                home_advantage_for=fx.home, decide_winner=is_playoff,
            )
            results.append(result)
            if is_playoff:
                playoff_round_results[playoff_round_of_position[i - regular_count]].append(result)
            else:
                standings.add_result(result)

        # Stage names by real distance-from-the-final (1 = Final, 2 =
        # Semi-final, ...) by BOTH distance-from-final and that round's own
        # match count - distance alone isn't enough: Top 14's real top-6
        # format plays its OWN round of 2 matches/4 teams twice in a row
        # (first the "barrage" play-in - the two already-qualified top 2
        # seeds sit it out - then the true semi-final including those 2
        # seeds), so a round 3-from-the-final with only 2 matches is a
        # barrage, not a "quarter-final" the way URC's real round 3-from-
        # the-final (4 matches/8 teams) actually is. Covers every real
        # bracket shape seen across these 3 leagues (Premiership top4,
        # Top 14 top6 w/ barrages, URC top8) without hardcoding any one
        # league's exact format.
        bracket: List[BracketRound] = []
        champion: Optional[str] = None
        for round_idx, rnd in enumerate(playoff_rounds):
            rounds_from_final = len(playoff_rounds) - round_idx
            if rounds_from_final == 1:
                stage = "Final"
            elif rounds_from_final == 2 and len(rnd) == 2:
                stage = "Semi-final"
            elif len(rnd) == 4:
                stage = "Quarter-final"
            elif len(rnd) == 8:
                stage = "Round of 16"
            elif len(rnd) == 2:
                stage = "Barrage"
            else:
                stage = f"Playoff round {round_idx + 1}"
            fxs = [Fixture(home=fx.home, away=fx.away, round_no=round_idx, stage=stage) for fx in rnd]
            round_results = playoff_round_results[round_idx]
            bracket.append(BracketRound(stage=stage, fixtures=fxs, results=round_results))
            if round_idx == len(playoff_rounds) - 1 and len(round_results) == 1:
                champion = round_results[0].winner.name if round_results[0].winner else None
        self.current_bracket = bracket

        name = f"{LEAGUE_DISPLAY_NAMES.get(league_key, league_key.replace('_', ' ').title())} {season} (real fixtures, simulated)"
        return attach_tournament_awards(TournamentReport(
            name=name, standings=standings, results=results, bracket=bracket, champion=champion,
        ))

    # -- 2026 Nations Championship (real round-robin + generated finals) -
    def run_nations_championship(self, year: int = 2026, seed: Optional[int] = None) -> TournamentReport:
        """Replays the real 36-fixture North-pool-vs-South-pool round robin
        (see `real_fixtures.load_real_fixtures("nations_championship", ...)`
        and `data/sources/nations_championship_2026.py`), then plays the
        real competition's actual "Finals weekend" structure: each pool's
        Nth-ranked team (by our own simulated bonus-point standings, via
        `standings.py` - the same table-building logic every other
        tournament format here already reuses) plays the other pool's
        Nth-ranked team - 1st v 1st is the Grand Final, 2nd v 2nd down to
        6th v 6th a placement match, six single matches with no further
        elimination bracket.

        IMPORTANT HONESTY NOTE: as of this writing the real 2026 Finals
        weekend (27-29 Nov 2026) hasn't been played, and the real pairings
        aren't published anywhere yet - they're explicitly rank-dependent
        on the real competition's own real standings, which don't exist
        yet either. The finals pairings this method generates are entirely
        OUR OWN construction: computed from OUR engine's simulated results
        of the real round-robin fixtures, following the real competition's
        known PAIRING RULE (Nth v Nth) - not a claim or prediction about
        what the real 2026 Finals weekend will actually produce. This is
        the same honesty convention `run_world_cup_2027` already uses for
        its own not-yet-played bracket.
        """
        pool_teams = {"North": sorted(NORTH_POOL), "South": sorted(SOUTH_POOL)}
        real_fixtures: List[RealFixture] = load_real_fixtures("nations_championship", str(year))
        if not real_fixtures:
            raise ValueError(
                f"No fixtures recovered for 'nations_championship' in {year} - "
                f"the dataset may not cover that season."
            )

        pool_standings = {name: Standings(teams) for name, teams in pool_teams.items()}
        self.current_stage = "Nations Championship - round-robin stage"
        self.current_pools = pool_standings
        results: List[MatchResult] = []
        counter = 0
        for fx in real_fixtures:
            # Real round-robin fixture - genuine `fx.home` gets the real,
            # scoped home_advantage (see `MatchEngine.__init__`). The 6
            # generated finals-weekend matches below are deliberately
            # NEUTRAL - see that loop's own comment.
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                home_advantage_for=fx.home,
            )
            counter += 1
            results.append(result)
            # Every real fixture here is cross-pool (a North union vs. a
            # South union - see `nations_championship_2026.py`'s pool
            # docstring), so `Standings.add_result` (generic `Standings`
            # behaviour, see `standings.py`) auto-adds a row for BOTH teams
            # involved, regardless of which pool's `Standings` object we
            # call it on - every fixture satisfies both the North and the
            # South "home/away in pool" condition below, so without
            # pruning, each pool's table would accumulate rows for every
            # team in the whole competition. We prune each pool's table
            # back to just its own 6 members immediately after every
            # result (not just once at the end of the loop) so that
            # `self.current_pools` - which live/in-progress callers such as
            # `_tournament_progress_json` read directly off this same dict
            # mid-run - is always correctly pool-separated, not just the
            # final report.
            if fx.home in NORTH_POOL or fx.away in NORTH_POOL:
                pool_standings["North"].add_result(result)
            if fx.home in SOUTH_POOL or fx.away in SOUTH_POOL:
                pool_standings["South"].add_result(result)
            for name, teams in pool_teams.items():
                standings = pool_standings[name]
                standings.rows = {t: standings.rows[t] for t in teams if t in standings.rows}

        north_table = pool_standings["North"].table()
        south_table = pool_standings["South"].table()

        def _ordinal(n: int) -> str:
            if 10 <= n % 100 <= 20:
                suffix = "th"
            else:
                suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
            return f"{n}{suffix}"

        finals_fixtures: List[Fixture] = []
        for rank in range(6):
            stage = "Grand Final" if rank == 0 else f"Placement match ({_ordinal(rank + 1)})"
            finals_fixtures.append(Fixture(
                home=north_table[rank].team, away=south_table[rank].team, round_no=1, stage=stage,
            ))

        self.current_stage = "Nations Championship - finals weekend"
        finals_round = BracketRound(stage="Finals weekend (our simulation's own rank-based pairings)", fixtures=finals_fixtures)
        self.current_bracket = [finals_round]
        finals_results: List[MatchResult] = []
        for fx in finals_fixtures:
            # Rank-paired, constructed fixtures (real-world equivalent: a
            # neutral Twickenham/London finals weekend, not either team's
            # home ground - see the method docstring) - deliberately NO
            # home_advantage for either side, `home_advantage_for` left at
            # its default `None`. Every one of these 6 matches (the Grand
            # Final AND the 5 placement matches) is still a single,
            # decisive, no-rematch occasion, so all 6 get `decide_winner=True`
            # (see `MatchEngine.decide_winner`) - a genuine tie must never
            # silently default to the home side.
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                decide_winner=True,
            )
            counter += 1
            finals_results.append(result)
            results.append(result)
        finals_round.results = finals_results

        # Every finals-weekend match's real decisive winner (`result.winner`
        # is now guaranteed non-None - see above), keyed by stage name, not
        # just the Grand Final's - future-proofs any later UI that wants to
        # show the full finals-weekend placements, even though nothing else
        # consumes a "placement" ranking today.
        finals_placements: Dict[str, str] = {
            fx.stage: result.winner.name for fx, result in zip(finals_fixtures, finals_results)
        }
        champion = finals_placements[finals_fixtures[0].stage]
        name = (
            f"Nations Championship {year} (real round-robin fixtures, simulated; "
            f"finals weekend generated from OUR OWN simulated standings - not a real-world prediction)"
        )
        return attach_tournament_awards(TournamentReport(
            name=name, pools=pool_standings, results=results,
            bracket=[finals_round], champion=champion,
            finals_placements=finals_placements,
        ))

    # -- 2027 Rugby World Cup (real draw, no fixtures exist yet) ---------
    def run_world_cup_2027(self, fixture_mode: str = "specific", seed: Optional[int] = None) -> TournamentReport:
        """`fixture_mode`: "specific" plays each pool's round-robin in the
        fixed order the pool was drawn in; "random" shuffles each pool's
        team order first (same pools, just a different match order) -
        there's no real fixture list to replay since the tournament hasn't
        been played, only a real draw (see `world_cup_2027.py`)."""
        import random

        from .world_cup_2027 import HOST_NATION, POOLS_2027, THIRD_PLACE_PAIRINGS

        if fixture_mode not in ("specific", "random"):
            raise ValueError("fixture_mode must be 'specific' or 'random'")
        self.is_world_cup = True
        rng = random.Random(seed)
        # Real host nation (Australia, 2027) - only their own matches get
        # home_advantage; every other match (the vast majority) stays
        # neutral - see `world_cup_2027.HOST_NATION`.
        host_nation = HOST_NATION[2027]

        pool_letters = list(POOLS_2027.keys())  # ["A", "B", "C", "D", "E", "F"]
        pools = {name: list(teams) for name, teams in POOLS_2027.items()}
        if fixture_mode == "random":
            for teams in pools.values():
                rng.shuffle(teams)

        pool_standings: Dict[str, Standings] = {}
        self.current_stage = "Pool stage"
        self.current_pools = pool_standings
        all_results: List[MatchResult] = []
        counter = 0
        for pool_name, teams in pools.items():
            standings = Standings(teams)
            pool_standings[f"Pool {pool_name}"] = standings
            for fx in round_robin(teams):
                adv = host_nation if host_nation in (fx.home, fx.away) else None
                result = self._play(
                    fx.home, fx.away, seed=None if seed is None else seed + counter,
                    home_advantage_for=adv,
                )
                counter += 1
                standings.add_result(result)
                all_results.append(result)
            pool_standings[f"Pool {pool_name}"] = standings

        winner_by_letter, runner_up_by_letter, third_by_letter = {}, {}, {}
        for letter, standings in zip(pool_letters, pool_standings.values()):
            table = standings.table()
            winner_by_letter[letter] = table[0].team
            runner_up_by_letter[letter] = table[1].team
            third_by_letter[letter] = table[2]

        best_third_letters = sorted(
            pool_letters,
            key=lambda l: (
                third_by_letter[l].table_points,
                third_by_letter[l].points_diff,
                third_by_letter[l].points_for,
            ),
            reverse=True,
        )[:4]
        # Official permutation table: given which 4 pools' third-placed
        # teams qualified, this says which one plays the winner of Pools
        # A/B/C/D - guarantees no Round-of-16 match is a same-pool rematch.
        slot_to_source = THIRD_PLACE_PAIRINGS[frozenset(best_third_letters)]
        third_opponent = {
            slot: third_by_letter[source].team for slot, source in slot_to_source.items()
        }

        r16_pairs = [
            (winner_by_letter["A"], third_opponent["A"]),
            (winner_by_letter["B"], third_opponent["B"]),
            (winner_by_letter["C"], third_opponent["C"]),
            (winner_by_letter["D"], third_opponent["D"]),
            (winner_by_letter["E"], runner_up_by_letter["D"]),
            (winner_by_letter["F"], runner_up_by_letter["B"]),
            (runner_up_by_letter["A"], runner_up_by_letter["E"]),
            (runner_up_by_letter["C"], runner_up_by_letter["F"]),
        ]
        r16_fixtures = [
            Fixture(home=home, away=away, round_no=1, stage="round-of-16")
            for home, away in r16_pairs
        ]

        bracket: List[BracketRound] = []
        self.current_bracket = bracket
        champion: Optional[str] = None
        fxs = r16_fixtures
        while True:
            self.current_stage = fxs[0].stage
            round_results = []
            for fx in fxs:
                adv = host_nation if host_nation in (fx.home, fx.away) else None
                # Knockout fixture - a genuine tie must never silently
                # default to the home side (see `MatchEngine.decide_winner`).
                result = self._play(
                    fx.home, fx.away, seed=None if seed is None else seed + counter,
                    home_advantage_for=adv, decide_winner=True,
                )
                counter += 1
                round_results.append(result)
                all_results.append(result)
            round_winners = [r.winner.name for r in round_results]
            bracket.append(BracketRound(stage=fxs[0].stage, fixtures=fxs, results=round_results))
            if len(round_winners) == 1:
                champion = round_winners[0]
                break
            # QF/SF/Final bracket order hasn't been published by World Rugby
            # (only the Round of 16 pairing rule above is official), so this
            # pairs consecutive winners in bracket order - a standard,
            # unofficial progression.
            fxs = next_knockout_round(round_winners)

        return attach_tournament_awards(TournamentReport(
            name=f"Rugby World Cup 2027 ({fixture_mode} pool order, real draw + official R16 pairing)",
            pools=pool_standings, results=all_results, bracket=bracket, champion=champion,
        ))

    # -- historical Rugby World Cups (1995-2023, professional era) ------
    def run_historical_world_cup(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        """Replays a real past World Cup's real pool groupings (read
        straight off that edition's Wikipedia squads page - see
        `historical_rwc.get_rwc_year_data` - not hand-entered), with the
        simple top-2-per-pool-advance format every edition before 2027
        used (no third-place wildcards, unlike `run_world_cup_2027`)."""
        from ..data.sources.historical_rwc import get_rwc_year_data
        from .world_cup_2027 import HOST_NATION

        self.is_world_cup = True
        pools, _squads = get_rwc_year_data(year)
        known = self.known_names()
        missing = [name for pool in pools.values() for name in pool if name not in known]
        if missing:
            raise ValueError(
                f"Missing a Team for: {', '.join(sorted(set(missing)))} - "
                f"draft every {year} World Cup participant before running it."
            )
        # Real host nation for this edition (see `world_cup_2027.HOST_NATION`
        # - only their own matches get home_advantage; every other match
        # stays neutral. `.get` rather than `[...]` since a year this
        # dataset doesn't otherwise cover would raise elsewhere first.
        host_nation = HOST_NATION.get(year)
        if year == 1999:
            return self._run_1999_world_cup(pools, seed=seed, host_nation=host_nation)

        return self._run_named_pools_and_knockout(
            pools, name=f"{year} Rugby World Cup (real draw, historical squads)",
            qualifiers_per_pool=2, seed=seed, host_nation=host_nation,
        )

    def _run_1999_world_cup(
        self, named_pools: Dict[str, List[str]], seed: Optional[int] = None,
        host_nation: Optional[str] = None,
    ) -> TournamentReport:
        """1999 is the one professional-era edition with a genuinely
        different format: 5 pools of 4, pool **winners** go straight to the
        quarter-finals (5 slots); the 5 pool **runners-up** plus the single
        best third-placed team play a quarter-final play-off round (3
        knockout matches) for the remaining 3 quarter-final slots. Every
        other edition (1995, 2003-2023) is a plain top-2-per-pool, which
        `_run_named_pools_and_knockout` already covers.

        The real 1999 play-off pairings (England v Fiji, Scotland v Samoa,
        Argentina v Ireland) came down to the actual pool letters each team
        was drawn into, not a published general rule for an arbitrary
        set of results - so this reproduces it as a letter-based pattern
        (runner-up B v runner-up C, runner-up A v runner-up D, best third
        v runner-up E) that happens to match the real bracket for the real
        1999 draw. It's the only way to generalize a one-off event, not an
        official formula - flagged here rather than presented as fact."""
        pool_standings = {pool_name: Standings(teams) for pool_name, teams in named_pools.items()}
        self.current_stage = "Pool stage"
        self.current_pools = pool_standings
        all_results: List[MatchResult] = []
        counter = 0
        for pool_name, teams in named_pools.items():
            for fx in round_robin(teams):
                adv = host_nation if host_nation in (fx.home, fx.away) else None
                result = self._play(
                    fx.home, fx.away, seed=None if seed is None else seed + counter,
                    home_advantage_for=adv,
                )
                counter += 1
                pool_standings[pool_name].add_result(result)
                all_results.append(result)

        letters = sorted(named_pools.keys())  # ["Pool A", ..., "Pool E"]
        winners, runners_up, thirds = {}, {}, {}
        for letter in letters:
            table = pool_standings[letter].table()
            winners[letter] = table[0].team
            runners_up[letter] = table[1].team
            thirds[letter] = table[2]

        # Best third by table points/diff/for - but if that happens to be
        # pool E's own third, pair it against E's runner-up would be a
        # same-pool rematch (the two already played each other in the pool
        # stage). Real 1999 never hit this (the best third, Argentina, was
        # from pool D), so there's no real precedent for it - fall back to
        # the next-best third rather than replay a pool match in the
        # knockout stage.
        thirds_by_rank = sorted(
            letters,
            key=lambda l: (thirds[l].table_points, thirds[l].points_diff, thirds[l].points_for),
            reverse=True,
        )
        best_third_letter = next(l for l in thirds_by_rank if l != letters[4])

        playoff_pairs = [
            (runners_up[letters[1]], runners_up[letters[2]]),  # B v C
            (runners_up[letters[0]], runners_up[letters[3]]),  # A v D
            (thirds[best_third_letter].team, runners_up[letters[4]]),  # best 3rd v E
        ]
        playoff_fixtures = [
            Fixture(home=home, away=away, round_no=1, stage="quarter-final play-off")
            for home, away in playoff_pairs
        ]
        self.current_stage = "quarter-final play-off"
        playoff_results = []
        for fx in playoff_fixtures:
            adv = host_nation if host_nation in (fx.home, fx.away) else None
            # Knockout fixture - a genuine tie must never silently default
            # to the home side (see `MatchEngine.decide_winner`).
            result = self._play(
                fx.home, fx.away, seed=None if seed is None else seed + counter,
                home_advantage_for=adv, decide_winner=True,
            )
            counter += 1
            playoff_results.append(result)
            all_results.append(result)
        playoff_winners = [r.winner.name for r in playoff_results]

        bracket: List[BracketRound] = [
            BracketRound(stage="quarter-final play-off", fixtures=playoff_fixtures, results=playoff_results),
        ]
        self.current_bracket = bracket
        qf_teams = [winners[l] for l in letters] + playoff_winners
        champion: Optional[str] = None
        round_teams = qf_teams
        first_round = True
        while len(round_teams) >= 2:
            fxs = knockout_bracket(round_teams) if first_round else next_knockout_round(round_teams)
            first_round = False
            self.current_stage = fxs[0].stage
            round_results = []
            for fx in fxs:
                adv = host_nation if host_nation in (fx.home, fx.away) else None
                # Knockout fixture - a genuine tie must never silently
                # default to the home side (see `MatchEngine.decide_winner`).
                result = self._play(
                    fx.home, fx.away, seed=None if seed is None else seed + counter,
                    home_advantage_for=adv, decide_winner=True,
                )
                counter += 1
                round_results.append(result)
                all_results.append(result)
            round_winners = [r.winner.name for r in round_results]
            bracket.append(BracketRound(stage=fxs[0].stage, fixtures=fxs, results=round_results))
            if len(round_winners) == 1:
                champion = round_winners[0]
                break
            round_teams = round_winners

        return attach_tournament_awards(TournamentReport(
            name="1999 Rugby World Cup (real draw, historical squads, "
                 "5-pool + quarter-final play-off format)",
            pools=pool_standings, results=all_results, bracket=bracket, champion=champion,
        ))

    # -- historical Six Nations Championship (2009-2021) ----------------
    def run_historical_six_nations(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        """Replays a historical Six Nations edition with that year's real
        squads (see `historical_six_nations.get_six_nations_year_data`) -
        plain round-robin + bonus-point table, same shape as `run_real`.
        For 2000-2008, this now replays the REAL chronological fixture
        order (`get_six_nations_year_fixtures` - parsed straight off the
        season's own article, see `season_match_pages.py`); for 2009-2021
        the real match-by-match order still isn't recoverable (the squads
        page it reads has no fixture list), so those years fall back to a
        synthetic generated order - the final table's shape (10 matches,
        everyone plays everyone once) is real either way, only the PLAYED
        ORDER differs by year range."""
        from ..data.sources.historical_six_nations import get_six_nations_year_data, get_six_nations_year_fixtures

        squads = get_six_nations_year_data(year)
        known = self.known_names()
        missing = [name for name in squads if name not in known]
        if missing:
            raise ValueError(
                f"Missing a Team for: {', '.join(sorted(missing))} - "
                f"draft every {year} Six Nations side before running it."
            )
        team_names = list(squads.keys())
        standings = Standings(team_names)
        self.current_stage = f"{year} Six Nations"
        self.current_standings = standings
        results: List[MatchResult] = []

        real_fixtures = get_six_nations_year_fixtures(year)
        if real_fixtures:
            order_note = "real fixture order"
            for i, (home, away, _hs, _as) in enumerate(real_fixtures):
                result = self._play(home, away, seed=None if seed is None else seed + i)
                standings.add_result(result)
                results.append(result)
        else:
            order_note = "synthetic fixture order"
            for i, fx in enumerate(round_robin(team_names)):
                result = self._play(fx.home, fx.away, seed=None if seed is None else seed + i)
                standings.add_result(result)
                results.append(result)
        return attach_tournament_awards(TournamentReport(
            name=f"{year} Six Nations Championship (historical squads, {order_note})",
            standings=standings, results=results,
        ))

    # -- historical Rugby Championship / Tri Nations (1996-2025) --------
    def run_historical_rugby_championship(self, year: int, seed: Optional[int] = None) -> TournamentReport:
        """Replays a historical Tri Nations (1996-2011)/Rugby Championship
        (2012+) edition with that year's real squads AND real chronological
        fixture order - both parsed straight off the season's own article
        (see `historical_rugby_championship.get_rugby_championship_year_data`/
        `season_match_pages.py`), same shape as `run_historical_six_nations`."""
        from ..data.sources.historical_rugby_championship import get_rugby_championship_year_data

        squads, fixtures = get_rugby_championship_year_data(year)
        known = self.known_names()
        missing = [name for name in squads if name not in known]
        if missing:
            raise ValueError(
                f"Missing a Team for: {', '.join(sorted(missing))} - "
                f"draft every {year} Rugby Championship/Tri Nations side before running it."
            )
        team_names = list(squads.keys())
        standings = Standings(team_names)
        competition = "Tri Nations Series" if year < 2012 else "Rugby Championship"
        self.current_stage = f"{year} {competition}"
        self.current_standings = standings
        results: List[MatchResult] = []
        for i, (home, away, _hs, _as) in enumerate(fixtures):
            result = self._play(home, away, seed=None if seed is None else seed + i)
            standings.add_result(result)
            results.append(result)
        return attach_tournament_awards(TournamentReport(
            name=f"{year} {competition} (historical squads, real fixture order)",
            standings=standings, results=results,
        ))
