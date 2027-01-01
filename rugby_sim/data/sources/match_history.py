"""What players did for one squad in one season, worked out from the dataset's
match logs.

National squads (`pool_builder.py`) and club squads (`club_pool_builder.py`)
use the same calculation. They only differ in which matches count.
"""

from __future__ import annotations

from collections import Counter
from typing import Collection, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from ...models.player import person_key
from ...models.position import Position
from .attribute_mapping import DEFAULT_UNION_STRENGTH, UNION_STRENGTH
from .missing_sources import remembered
from .person_names import plain_name
from .position_mapping import Positions, positions_of_label, positions_played
from .rugby_data_client import fetch_player_history, fetch_team_matches
from .union_registry import NATION_TO_CODE

# With fewer matches than this a season says too little on its own. Most
# often the player was injured for the rest of it, not suddenly worse.
THIN_SAMPLE_MATCHES = 6

# Statistics that are worth more against a strong opponent.
_WEIGHTED_COLUMNS = frozenset((
    "tackles_made", "tackles_missed", "dominant_tackles", "carries", "metres_carried", "line_breaks",
    "defenders_beaten", "offloads", "passes", "turnovers_lost", "turnovers_won", "kicks", "lineouts_won",
))
# Averaged over the matches where they are known, not added up.
_RATE_COLUMNS = frozenset(("kick_percent_success", "weight_kg", "height_cm"))


class SeasonForm(NamedTuple):
    """One player's season for one squad."""
    matches: int
    stats: pd.Series  # total of every statistic over those matches
    positions: Positions
    proven_in: int  # the matches these numbers rest on: more than `matches` if other seasons helped
    season: str = ""  # whose numbers they are
    last_match: str = ""  # the last day he was in this squad, in any season: "20240608"

    @property
    def position(self) -> Position:
        """His usual one."""
        return self.positions[0]


def era_label(season: str) -> str:
    """'2026' -> "'26", the way `Player.era` writes it."""
    return f"'{season[-2:]}"


def opponent_quality_weight(opponent: object) -> float:
    """How much a match against this opponent counts: 0.6 or so for the
    weakest unions, 1.5 for a Tier 1 nation, 1 for a team without a known
    strength (every club)."""
    code = NATION_TO_CODE.get(str(opponent).strip())
    return 1.0 if code is None else 0.5 + UNION_STRENGTH.get(code, DEFAULT_UNION_STRENGTH)


# The dataset puts both squads of a match between two clubs of Tokyo on the same side.
_MIXED_UP_COMPETITION = "5aa5983c"  # Japan Rugby League One


class MatchHistory:
    """One player's matches as plain arrays. Squads ask for a few of them at a
    time, thousands of times over, which is far too slow through pandas."""

    def __init__(self, matches: pd.DataFrame):
        self.names = matches["name"].tolist()
        self.teams = matches["team"].tolist()
        self.team_ids = matches["team_id"].tolist()
        self.competitions = matches["competition_id"].tolist()
        self.days = [_day(date) for date in matches["game_date"]]
        self.seasons = [day[:4] for day in self.days]
        self._put_on_the_right_side()
        self._labels = matches["position"].tolist()
        self._positions: Dict[str, Positions] = {}  # season -> where he played

        statistics = _with_clear_meaning(matches.select_dtypes("number"))
        self._columns = statistics.columns
        self._is_rate = np.array([column in _RATE_COLUMNS for column in self._columns])
        self._values = np.ascontiguousarray(statistics.to_numpy(dtype=float).T)  # one row per statistic
        weights = np.array([opponent_quality_weight(name) for name in matches["team_vs"]])
        for i, column in enumerate(self._columns):
            if column in _WEIGHTED_COLUMNS:
                self._values[i] *= weights

    def _put_on_the_right_side(self) -> None:
        """His club is the one he played most of the matches around that day for."""
        rows = [i for i, competition in enumerate(self.competitions) if competition == _MIXED_UP_COMPETITION]
        rows.sort(key=lambda i: self.days[i])
        clubs = [self.team_ids[i] for i in rows]
        for n, i in enumerate(rows):
            first = max(0, min(n - 2, len(rows) - 5))
            self.team_ids[i] = Counter(clubs[first:first + 5]).most_common(1)[0][0]

    def nearest_form(self, season: str, rows: List[int]) -> Optional[SeasonForm]:
        """`form` of that season, or of the one closest to it. Of a few months
        we only have the match-day squads (the Top 14 in autumn 2024)."""
        seasons = sorted({self.seasons[i] for i in rows}, key=lambda year: (abs(int(year) - int(season)), -int(year)))
        return next((form for year in seasons if (form := self.form(year, rows))), None)

    def form(self, season: str, rows: List[int]) -> Optional[SeasonForm]:
        """The season's totals over `rows` (positions in the lists above), or
        None without a usable match. A season of fewer than
        `THIN_SAMPLE_MATCHES` matches is mixed with the latest fuller season
        before it; the fewer matches, the more the earlier one counts."""
        def totals(year: str) -> Optional[SeasonForm]:
            return self._totals([i for i in rows if self.seasons[i] == year], self.positions(season))

        current = totals(season)
        if current is not None:
            current = current._replace(season=season)
        if current is None or current.matches >= THIN_SAMPLE_MATCHES:
            return current
        for year in sorted({s for s in self.seasons if s < season}, reverse=True):
            earlier = totals(year)
            if earlier is not None and earlier.matches >= THIN_SAMPLE_MATCHES:
                return self._mixed(current, earlier)
        return current

    def average_season(self) -> Optional[SeasonForm]:
        """Every match on record, for whichever team, as one average season."""
        career = self._totals(range(len(self.seasons)), self.positions(max(self.seasons)))
        if career is None:
            return None
        seasons = len(set(self.seasons))
        return career._replace(
            matches=max(1, round(career.matches / seasons)),
            stats=career.stats / np.where(self._is_rate, 1, seasons))

    def positions(self, season: str) -> Positions:
        """Where he played for all his teams that season and the one before;
        if those matches say too little, in his whole career."""
        if season not in self._positions:
            recent = (season, str(int(season) - 1))
            labels = [label for label, year in zip(self._labels, self.seasons) if year in recent]
            enough = sum(bool(positions_of_label(label)) for label in labels) >= THIN_SAMPLE_MATCHES
            self._positions[season] = positions_played(labels if enough else self._labels)
        return self._positions[season]

    def _totals(self, rows: Sequence[int], positions: Positions) -> Optional[SeasonForm]:
        if not len(rows) or not positions:
            return None
        values = np.take(self._values, rows, axis=1)
        totals = np.nansum(values, axis=1)
        for i in np.flatnonzero(self._is_rate):
            known = np.count_nonzero(~np.isnan(values[i]))
            totals[i] = totals[i] / known if known else np.nan
        return SeasonForm(len(rows), pd.Series(totals, index=self._columns), positions, len(rows))

    def _mixed(self, current: SeasonForm, earlier: SeasonForm) -> SeasonForm:
        share = current.matches / THIN_SAMPLE_MATCHES
        matches, earlier_matches = (np.where(self._is_rate, 1, form.matches) for form in (current, earlier))
        per_match = current.stats / matches * share + earlier.stats / earlier_matches * (1 - share)
        return current._replace(stats=per_match * matches, proven_in=THIN_SAMPLE_MATCHES)


def _day(date: object) -> str:
    """"20240608"."""
    return str(date)[:10].replace("-", "")


def _with_clear_meaning(statistics: pd.DataFrame) -> pd.DataFrame:
    """Two columns say something else than their name in part of the matches:
    the success rate is 0 for everybody who didn't kick at goal, and a hooker's
    `lineouts_won` are his throws only where `total_lineouts` is known."""
    statistics = statistics.copy()
    if "kick_percent_success" in statistics:
        statistics["kick_percent_success"] = statistics["kick_percent_success"].where(lambda rate: rate > 0)
    if "total_lineouts" in statistics:
        statistics["throws_won"] = statistics["lineouts_won"].where(statistics["total_lineouts"] > 0)
    return statistics


@remembered
def match_history(player_id: str) -> Optional[MatchHistory]:
    matches = fetch_player_history(player_id)
    return None if matches is None or matches.empty else MatchHistory(matches)


def squad_form(last_days: Mapping[str, str], season: str, team_column: str,
               teams: Collection[str], competitions: Collection[str]) -> Dict[str, SeasonForm]:
    """{name: form} of one squad in `season`. `last_days` are the people in it
    (`players_in_season`), `team_column` is the `MatchHistory` list that
    `teams` is looked up in.

    The dataset has some people under two ids, not always spelled the same
    (Scotland's Tuipulotu and Tu'ipulotu), so the id with more matches wins."""
    squad: Dict[str, Tuple[str, SeasonForm]] = {}
    for player_id, last_day in last_days.items():
        history = match_history(player_id)
        if history is None:
            continue
        for_team = [i for i, team in enumerate(getattr(history, team_column)) if team in teams]
        form = history.nearest_form(season, [i for i in for_team if history.competitions[i] in competitions])
        if form is None:
            continue
        name = plain_name(history.names[for_team[0]])
        key = person_key(name)
        last_match = max(last_day, *(history.days[i] for i in for_team))
        if key in squad:
            last_match = max(last_match, squad[key][1].last_match)
        if key not in squad or form.matches > squad[key][1].matches:
            squad[key] = (name, form)
        squad[key] = (squad[key][0], squad[key][1]._replace(last_match=last_match))
    return dict(squad.values())


def players_in_season(team_id: str, season: str) -> Dict[str, str]:
    """Ids of everybody in a match-day squad of this team in `season`, each
    with the last day he was in one of them, in any season."""
    matches = fetch_team_matches(team_id)
    if matches is None or matches.empty:
        return {}
    last_days: Dict[str, str] = {}
    in_season = set()
    for date, players in zip(matches["game_date"], matches["players"]):
        day = _day(date)
        for player in players if players is not None else ():
            last_days[player] = max(day, last_days.get(player, ""))
            if day.startswith(season):
                in_season.add(player)
    return {player: last_days[player] for player in sorted(in_season)}


def latest_season_with_players(team_id: str) -> Optional[str]:
    """The last year with a match-day squad on record. Many smaller unions'
    latest matches come without one, so the date alone isn't enough."""
    matches = fetch_team_matches(team_id)
    if matches is None or matches.empty:
        return None
    named = matches["players"].apply(lambda players: players is not None and len(players) > 0)
    return max((str(date)[:4] for date in matches.loc[named, "game_date"]), default=None)
