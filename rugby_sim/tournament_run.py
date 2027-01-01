"""A running tournament: the work its background thread does, and its save file.

`api_tournament.py` holds the routes. One without a team of the user's is played to its end
at once and isn't saved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Collection, Dict, Iterable, List, Optional

from .competition_json import EVERY_UNION, short_stage
from .engine.results import MatchResult
from .fixture_pause import user_fixture_hook
from .kept_match import who_plays
from .models import Player, Team
from .saves import read_save, write_save
from .tournament.competitions import COMPETITIONS, Competition, new_tournament, year_of
from .tournament.pausable import PausableSession
from .tournament.report import TournamentReport
from .tournament.tournament import SavedResults
from .webapp_state import _register

# Everything about a tournament that can't be worked out from its results.
_SAVED_FIELDS = ("setup", "teams", "squads", "my_team", "engine", "tactics", "favored_player", "sheet")


@dataclass
class TournamentSession(PausableSession):
    setup: dict  # `type`, and what that type needs, see `tournament/competitions.py`
    # Who takes part, see `Tournament`.
    teams: Dict[str, Team] = field(default_factory=dict)
    squads: Dict[str, List[Player]] = field(default_factory=dict)
    report: Optional[TournamentReport] = None

    @property
    def competition(self) -> Competition:
        return COMPETITIONS[self.setup["type"]]

    @property
    def ranked(self) -> Collection[str]:
        """Whose place in the world ranking can change."""
        if self.competition.team_kind == "club" or self.setup["type"] == "custom":
            return ()
        if not self.competition.historical:
            return EVERY_UNION
        return {name for pool in self.competition.entrants(self.setup).values() for name in pool}

    def play(self, saved_results: Iterable[MatchResult] = ()) -> None:
        """The work of its background thread."""
        self.tournament = new_tournament(
            self.setup["type"], self.setup, teams=self.teams, squads=self.squads, my_team=self.my_team, sheet=self.sheet,
            pause_hook=user_fixture_hook(self, before_stop=self.save), saved_results=SavedResults(saved_results),
            on_match_played=lambda home, away, result: self.all_results.append(result),
        )
        self.report = self.competition.run(self.tournament, self.setup)
        self.save()

    def save(self) -> None:
        if self.save_id is None:
            return
        summary = {
            "mode": "tournament", "title": f"{self.my_team}, {self.competition.title(self.setup)}", "my_team": self.my_team,
            "code": self.competition.code(self.setup), "year": year_of(self.setup), "played": self.matches_of_mine,
            "stage": short_stage(self.tournament.current_stage or ""), "finished": self.report is not None,
            "fixture": self.match and who_plays(self.match), "results": len(self.all_results),
        }
        write_save(self.save_id, summary, {**{name: getattr(self, name) for name in _SAVED_FIELDS}, "results": self.all_results})


def continue_tournament(save_id: str) -> TournamentSession:
    """Returns once it has reached the stop it was saved at. Raises FileNotFoundError or
    ValueError."""
    content = read_save(save_id)
    results = content.pop("results")
    session = TournamentSession(**content, save_id=save_id)
    for squad in (*session.squads.values(), *(team.lineup.matchday_squad() for team in session.teams.values())):
        _register(squad)
    session.start(lambda: session.play(results))
    return session
