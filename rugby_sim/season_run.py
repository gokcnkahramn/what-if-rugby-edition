"""A running season: the work its background thread does, from the first match, or from where a
save left off, to the end. `api_season.py` holds the routes, `season_saves.py` the save file.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from .career.countries import national_squad
from .career.market import JOKER, Market
from .career.seasons import other_clubs
from .data.sources.club_registry import CLUBS_BY_CODE
from .engine.results import MatchResult
from .fixture_pause import user_fixture_hook
from .models import Player
from .season_saves import save_season
from .tournament.club_fixtures import load_real_club_fixtures
from .tournament.season import SeasonSession, run_season
from .tournament.season_plan import SeasonFixtureBlock
from .webapp_state import _register

# Nobody publishes when a league lets its clubs replace injured players. Half of its matches
# are over then.
_WINDOW_OPENS_AFTER = 0.5


class SeasonRun:
    def __init__(self, session: SeasonSession, saved_results: Iterable[MatchResult] = ()):
        self.session, self.saved_results = session, list(saved_results)
        self.clubs = other_clubs(session) if session.team_kind == "club" else None
        self.window_day = self._window_day()

    def __call__(self) -> None:
        session = self.session
        run_season(
            session, [self._squads_for(block) for block in session.blocks],
            pause_hook=user_fixture_hook(session, before_stop=lambda: save_season(session)),
            before_match=self._before_match, saved_results=self.saved_results,
        )
        save_season(session)

    def _squads_for(self, block: SeasonFixtureBlock) -> Dict[str, List[Player]]:
        session, squads = self.session, {}
        for name in block.team_names:
            squad = (session.squad if name == session.my_team else self.clubs.squads.get(name) if self.clubs
                     else national_squad(name, session.year))
            if not squad:
                raise ValueError(f"No roster available for {name} in {session.year}.")
            _register(squad)
            squads[name] = squad
        return squads

    # -- the window in the middle of a club's season ------------------------------------------

    def _window_day(self) -> Optional[str]:
        """Halfway through the matches of the user's own league, the first competition of a club.
        One that comes to a European cup by invitation has no league in the data."""
        session = self.session
        if self.clubs is None or session.window_is_over:
            return None
        league = session.blocks[0]
        fixtures = league.fixtures or load_real_club_fixtures(league.key, str(session.year))
        return fixtures[int(len(fixtures) * _WINDOW_OPENS_AFTER)].date

    def _before_match(self, day: Optional[str]) -> None:
        if self.window_day and day and day >= self.window_day:
            self.window_day = None
            if len(self.session.all_results) >= len(self.saved_results):  # otherwise it is long over
                self._open_window()

    def _open_window(self) -> None:
        session, career = self.session, self.session.career
        parts = CLUBS_BY_CODE[session.nation_code], session.squad, self.clubs, career, session.transfer_log
        # It may have been open already when the game was closed.
        session.market = Market(*parts) if career.window else Market.opened(JOKER, *parts)
        save_season(session)
        session.stop_for_user("transfer_window")
        session.market = career.window = None
        session.window_is_over = True
