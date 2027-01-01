"""The Old Engine: a match told as a series of possessions ("drives").

`MATCH_ENGINE_MODEL.md` next to this file explains the model: what decides a
drive, every formula, and what is left out. Nothing here knows the real
result of a fixture; every chance comes from the line-ups the user built.

This module only runs the match: kickoff, one drive after the other, pauses,
full time. What happens inside a drive is in `old/`, one module per subject:

    territory          where the ball is
    possession         who has it next, and how play goes on
    drives, phases     one possession that can decide something, and its phases
    chances            how likely a try, a break or an attacking kick is
    set_pieces         scrums and lineouts
    territorial_kicks  kicks from hand that give up the ball for ground
    scoring            tries, kicks at goal, penalty decisions
    routine_play       the possessions in between, which never change the score
    cards, personnel   cards; injuries, replacements and swaps
    stamina            tiredness
    form_and_momentum  the day's form and the run of play
    game_plan          tactics, chosen or derived from the line-up
    knockout           extra time, sudden death, kicking competition
    box_score          who did what: the statistics
    telling            the commentary (its words are in `phrases.py`, for both engines)

Everything a match changes belongs to the `MatchEngine` object, which works
on a copy of the starting XV, so a `Team` can play any number of matches.
"""

from __future__ import annotations

import random
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from ..models.position import CATEGORY_POSITION_GROUPS
from ..models.team import SquadSlot, Team
from .commentary import CommentaryEvent
from .old.box_score import BoxScore
from .old.cards import Cards
from .old.chances import Chances
from .old.drives import Drives
from .old.form_and_momentum import FormAndMomentum
from .old.game_plan import GamePlan
from .old.knockout import Knockout
from .old.personnel import Personnel
from .old.phases import Phases
from .old.possession import Possession
from .old.routine_play import RoutinePlay
from .old.scoring import Scoring
from .old.set_pieces import SetPieces
from .old.stamina import Stamina
from .old.territorial_kicks import TerritorialKicks
from .old.telling import Telling
from .old.territory import Territory
from .phrases import Narrator
from .results import MatchResult, PlayerMatchStats, TeamMatchStats
from .rules.form import MOMENTUM_RATING_DELTA, Mood
from .rules.replacements import Coach
from .rules.zones import Side, Zone


class MatchEngine(Territory, Possession, Knockout, Stamina, FormAndMomentum, GamePlan, Personnel, Cards, SetPieces,
                  Chances, Drives, Phases, TerritorialKicks, Scoring, RoutinePlay, BoxScore, Telling):
    def __init__(self, home: Team, away: Team, seed: Optional[int] = None,
                 weather: str = "dry", initial_condition: Optional[Dict[int, float]] = None,
                 home_advantage_for: Optional[str] = None, decide_winner: bool = False,
                 tactics: Optional[Dict[str, Dict[str, str]]] = None,
                 decision_teams: Optional[Iterable[str]] = None,
                 team_legacy_rating: Optional[Dict[str, float]] = None,
                 favored_players: Optional[Dict[str, str]] = None, mood: Optional[Mood] = None):
        """`home_advantage_for`: the team that is really at home and plays a
        little better (`HOME_ADVANTAGE`), None at a neutral venue. Usually
        `home`, but the host of a World Cup can be drawn as the away side.

        `decide_winner`: a match that is level goes on until there is a winner
        (`old/knockout.py`).

        `initial_condition`: `id(player)` -> condition (0-100) at kick-off, for
        players who come in tired (`tournament/tiredness.py`).

        `tactics`: team name -> axis (`TACTIC_CHOICES`, or "kick_style") ->
        choice. What nobody chooses follows from the players on the field.

        `decision_teams`: names of the teams with a manager. The match waits
        for a decision whenever they win a penalty, and nobody comes on but by
        their orders or their plan (but see `assistant_in_charge`).

        `favored_players`: team name -> who is to see more of the ball
        (`FAVORED_PLAYER_BOOST`). `mood`: everybody's form, if known already."""
        self.home = home
        self.away = away
        self.home_advantage_for = home_advantage_for
        self.team_legacy_rating = team_legacy_rating
        self.decide_winner = decide_winner
        self.weather = weather  # "dry" | "wet" | "windy" - mild modifiers
        self.rng = random.Random(seed)
        self._mood = mood or Mood()  # form and momentum, the bench included
        self._on_the_day: Dict[int, Tuple[float, float]] = {}  # `FormAndMomentum._today`

        # Every part of the match keeps its own.
        self._set_up_possession()
        self._set_up_knockout()
        self._set_up_cards()
        self._set_up_personnel(decision_teams or ())
        self._set_up_stamina(initial_condition or {})
        self._set_up_game_plan(tactics or {}, favored_players or {})
        self._set_up_the_story(seed)

        self._minute = 0
        self._territory_minutes: Dict[str, float] = {}
        # The penalty the match waits with (`resolve_pending_decision`).
        self._pending_penalty: Optional[dict] = None
        self.result: Optional[MatchResult] = None
        self._started = False
        self._finalized = False

    def _set_up_the_story(self, seed: Optional[int]) -> None:
        """All that never counts for the result: the play between the drives, who did what, the
        words of the commentary. It has dice of its own."""
        self._routine_rng = random.Random(None if seed is None else f"{seed}/routine")
        self._routine_minute = 0
        self._whistled: Dict[str, int] = {self.home.name: 0, self.away.name: 0}  # penalties of the drives
        self._player_stats: Dict[tuple, PlayerMatchStats] = {}  # keyed by (team_name, id(player))
        self._shares: Dict[tuple, tuple] = {}  # `BoxScore._worker`, worked out once for every drive
        self._narrator = Narrator(self._routine_rng)
        self.on_line: Callable[[CommentaryEvent], None] = lambda line: None  # called with every line of the commentary

    @property
    def minute(self) -> int:
        return self._minute

    @property
    def pending_penalty(self) -> Optional[dict]:
        """What the manager has to decide before the match goes on."""
        return self._pending_penalty

    def start(self) -> None:
        """Before kick-off: checks both line-ups and copies them. Only the first call
        does anything."""
        if self._started:
            return
        for team in (self.home, self.away):
            problems = team.lineup.validate()
            if problems:
                raise ValueError(f"{team.name} lineup invalid: {problems}")

        for team in (self.home, self.away):
            self._active[team.name] = {
                pos: SquadSlot(position=slot.position, player=slot.player)
                for pos, slot in team.lineup.starters.items()
            }
            self._bench[team.name] = list(team.lineup.bench)
            self._coaches[team.name] = Coach(team.lineup.bench, self.rng)
            for player in team.lineup.matchday_squad():
                self._stamina[id(player)] = self._initial_condition.get(id(player), 100.0)
                self._mood.arrives(player, self.rng)

        for team in (self.home, self.away):
            self._best_kicker(team)

        self.result = MatchResult(
            home=self.home, away=self.away,
            home_advantage_for=self.home_advantage_for,
        )
        self.result.stats[self.home.name] = TeamMatchStats()
        self.result.stats[self.away.name] = TeamMatchStats()
        self._minute = 0
        self._territory_minutes = {self.home.name: 0.0, self.away.name: 0.0}
        self._zone = Zone.MIDFIELD
        self._side = Side.MIDDLE
        self._started = True

    def _advance_one_drive(self) -> None:
        attacking, defending = self._pick_attacking_team()
        since = self._minute
        self._minute = min(self._current_period_cap(), since + self.rng.randint(1, 4))
        minutes = self._minute - since
        self._plans.clear()
        self._shares.clear()
        self._on_the_day.clear()
        for team, other in ((attacking, defending), (defending, attacking)):
            self._expire_cards(team, self._minute)
            self._decay_stamina(team, other, minutes)
        self._note_minutes(minutes)
        self._note_territory(minutes)

        self._play_between(attacking, defending, self._drive_origin(), since)
        outcome = self._resolve_drive(attacking, defending)
        # Else the match waits for the manager: `resolve_pending_decision`.
        if self._pending_penalty is None:
            self._after_the_drive(defending, outcome)
            self._before_the_next_drive()

    def _before_the_next_drive(self) -> None:
        self._maybe_personnel_change(self._minute, self.result)
        self._maybe_announce_half_time()
        self._update_knockout_stage()

    def advance_to(self, minute: int, stop_on_incident_for: Optional[set] = None) -> MatchResult:
        """Plays on until this minute at least, unless the match is over or waits
        for the manager before that. Then changes can be made, and it goes on with
        another call.

        `stop_on_incident_for`: names of the teams whose injuries and red cards
        stop play at once, for a manager who wants to react."""
        self.start()
        while self._minute < minute and self._can_go_on():
            if self._drive_brings_an_incident(stop_on_incident_for):
                break
        return self.result

    def finish(self, stop_on_incident_for: Optional[set] = None) -> MatchResult:
        """Plays the rest of the match and completes the result. If the match has to
        wait for the manager, or stops as in `advance_to`, it isn't over yet, and
        this has to be called again."""
        self.start()
        while self._can_go_on():
            if self._drive_brings_an_incident(stop_on_incident_for) and not self.is_finished():
                return self.result
        if self._pending_penalty is None and not self._finalized:
            self._finalized = True
            for team in (self.home, self.away):
                self.result.stats[team.name].territory_pct = self.territory_pct(team)
            self.result.player_stats = list(self._player_stats.values())
            self.result.player_of_the_match = self._compute_player_of_the_match()
        return self.result

    def _can_go_on(self) -> bool:
        return not self.is_finished() and self._pending_penalty is None

    def _drive_brings_an_incident(self, for_teams: Optional[set]) -> bool:
        """Plays one drive. Was somebody of these teams hurt or sent off for good?"""
        injuries, cards = self.result.injury_details, self.result.card_details
        before = len(injuries), len(cards)
        self._advance_one_drive()
        new = injuries[before[0]:] + [card for card in cards[before[1]:] if card["card_type"] == "red"]
        return any(incident["team"] in for_teams for incident in new) if for_teams else False

    def run_interactive(self, checkpoint_minutes: List[int], on_checkpoint) -> MatchResult:
        """The whole match, with a call of `on_checkpoint(self, minute)` at each of
        these minutes, for replacements."""
        self.start()
        for target in sorted(checkpoint_minutes):
            if self.is_finished():
                break
            self.advance_to(target)
            on_checkpoint(self, self._minute)
        return self.finish()

    def run(self) -> MatchResult:
        """The whole match at once."""
        return self.finish()

    def _team_sub_rating(self, team: Team, category: str) -> float:
        """What a side has of something right now, 0-100: the average of those
        on the field who are there for it (`CATEGORY_POSITION_GROUPS`), or of
        all, each with his form, momentum and tiredness."""
        group = CATEGORY_POSITION_GROUPS.get(category)
        everybody = self._active[team.name].values()
        slots = [slot for slot in everybody if group is None or slot.position in group] or everybody
        total = 0.0
        for slot in slots:
            better, left = self._today(slot.player)
            total += max(1, min(100, slot.sub_ratings.get(category, 50) + better)) * left
        rating = total / len(slots) + self._team_momentum_level(team) * MOMENTUM_RATING_DELTA
        # Everything suffers with a man down (`_active_card_penalty`), but most
        # of all what he was there for.
        if group and any(position in group for position in self._sent_off_positions[team.name]):
            rating *= 0.85
        return rating

    @staticmethod
    def _clamp(value: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, value))
