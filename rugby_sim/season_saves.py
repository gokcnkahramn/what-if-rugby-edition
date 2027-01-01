"""The save file of a season (see `saves.py`), also what earlier versions have written."""

from __future__ import annotations

import logging
import pickle
from typing import Callable, List

from .career.career import Career
from .career.market import transfer_line
from .career.money import pay, transfer_budget
from .career.history import look_back
from .career.seasons import SUMMER, why_it_ends
from .competition_json import short_stage
from .data.sources.club_registry import CLUBS_BY_CODE
from .engine.results import MatchResult
from .kept_match import who_plays
from .models import Player
from .old_commentary import name_the_kinds
from .paths import save_root
from .saves import new_save_id, read_save, write_save
from .tournament.season import SeasonSession

logger = logging.getLogger(__name__)

# Everything about a season that can't be worked out from its results.
_SAVED_FIELDS = (
    "nation_code", "year", "blocks", "career", "team_kind", "my_team", "engine", "squad", "seed",
    "tactics", "favored_player", "sheet", "transfer_log", "window_is_over",
)


def save_season(session: SeasonSession) -> None:
    """A season that is over goes on with the next one, if there is one."""
    in_summer = session.status == SUMMER
    goes_on = session.finished and why_it_ends(session, look_back(session)) is None
    summary = {
        "mode": "season",
        "title": f"{session.my_team} {session.year}",
        "my_team": session.my_team,
        "code": _what_is_next(session), "year": session.year,
        "played": session.matches_of_mine,
        "stage": "Before the season" if in_summer else "After the season" if goes_on
                 else "The transfer window is open" if session.status == "transfer_window"
                 else session.tournament and short_stage(session.tournament.current_stage or ""),
        "finished": session.finished and not goes_on,
        "fixture": session.match and who_plays(session.match),
        "results": len(session.all_results),
    }
    content = {name: getattr(session, name) for name in _SAVED_FIELDS}
    write_save(session.save_id, summary, {**content, "in_summer": in_summer, "results": session.all_results})


def _what_is_next(session: SeasonSession) -> str:
    """The code of a competition, for its logo: the one of the next match or else the first of the year."""
    if session.part and not session.finished:
        return session.part.block.code
    return next(block.code for block in session.blocks if session.my_team in block.team_names)


def continue_season(save_id: str, run: Callable[[SeasonSession, List[MatchResult]], Callable[[], None]]) -> SeasonSession:
    """Starts a saved season again and returns once it has reached the stop it was saved at.
    `run`: makes its work, see `SeasonRun`. Raises FileNotFoundError or ValueError."""
    content = _as_it_is_today(read_save(save_id))
    results, in_summer = content.pop("results"), content.pop("in_summer")
    name_the_kinds(results)
    session = SeasonSession(**content, save_id=save_id, status=SUMMER if in_summer else "running")
    if not in_summer:
        session.start(run(session, results))
    return session


# -- earlier versions -----------------------------------------------------------------------

def _as_it_is_today(content: dict) -> dict:
    """Up to version 3 there was only one season. Every league had its own money then, and who
    had traded was saved with the whole squad."""
    if "career" in content:
        return content
    squads, windows = content.pop("roster_overrides", {}), content.pop("closed_windows", ())
    career = Career(moved={player.key: name for name, squad in squads.items() for player in squad})
    if content.get("team_kind") == "club":
        league = CLUBS_BY_CODE[content["nation_code"]].league
        pay(content["squad"], league)
        career.budget = transfer_budget(league, career.confidence)
    return {**content, "career": career, "window_is_over": bool(windows), "in_summer": False,
            "transfer_log": [_line_as_it_is_today(line) for line in content.get("transfer_log", ())]}


def _line_as_it_is_today(line: dict) -> dict:
    """Without what somebody cost, which was in another currency for every league."""
    who, came_from = Player(line["player_name"], line["to_club"], None), line["from_club"]
    return transfer_line(who, "" if came_from.startswith(("free agent", "buy-out")) else came_from, line["to_club"])


def convert_old_checkpoints() -> None:
    """Turns every `season_checkpoints/*.pkl` written by the first versions into a normal save,
    once. The original is kept next to it as `*.pkl.converted`."""
    for path in (save_root() / "season_checkpoints").glob("*.pkl"):
        try:
            with open(path, "rb") as f:
                old = pickle.load(f)
            _convert_old_checkpoint(old)
            path.rename(path.with_suffix(".pkl.converted"))
        except Exception as e:  # leave the file alone, the game starts without it
            logger.warning("[season] could not convert the old save %s: %s", path, e)


def _convert_old_checkpoint(old: dict) -> None:
    """Two things in that format can't be used as they are: every finished competition's results
    were stored twice, and the user's squad was stored as numbers that only had a meaning until
    the game was closed. The squad goes back to the club's own real one."""
    results = list({id(r): r for r in old["all_results"]}.values())
    content = {name: old[name] for name in (*_SAVED_FIELDS, "roster_overrides", "closed_windows") if name in old}
    content = _as_it_is_today({**content, "squad": list(old["pool"])})
    content.pop("in_summer")
    save_season(SeasonSession(**content, all_results=results, save_id=new_save_id()))
