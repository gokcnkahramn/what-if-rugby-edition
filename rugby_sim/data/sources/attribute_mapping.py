"""Turns what a player did in his matches into `Attributes`.

The dataset counts tackles, carries, kicks and so on; nobody measured pace or
strength. So each ability rests on the statistics that show most of it
(`_ABILITY_SHOWS_IN`): a player is ranked in them among everybody who plays
his position (`peer_groups.py`), and his rank is his place in that position's
range on the common scale (`ability_scale.py`). Few matches prove little, so
they leave him close to an unproven player.

Only columns that are filled in for every match are used. The dataset mixes
two providers, and the second one's columns (`kicks_from_hand`, `rucks_won`,
...) are empty for nearly all club matches: ranked in those, everybody is equal.
The full reference is ATTRIBUTE_MAPPING.md in this directory.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import fields
from typing import Dict, Iterable, List, Mapping, Tuple

from ...models.attributes import Attributes
from ...models.position import Position
from .ability_scale import UNPROVEN, attributes_at, rating

# Fewer players than this are no group to be ranked in.
MIN_PEER_SAMPLE = 5
# So many matches count as much as what is assumed about an unproven player.
_MATCHES_TO_PROVE = 3

# How strong a union is in general, 1.0 being a Tier 1 nation. Players are
# ranked among all internationals, but most of a small union's matches are
# against other small unions, which flatters them. Not a ranking claim, just
# enough of a gap that upsets stay rare.
UNION_STRENGTH: Dict[str, float] = {
    "ENG": 1.0, "FRA": 1.0, "IRE": 1.0, "SCO": 1.0, "WAL": 1.0, "ITA": 0.9,
    "NZL": 1.0, "AUS": 1.0, "RSA": 1.0, "ARG": 0.95, "JPN": 0.8, "FIJ": 0.8,
    "GEO": 0.7, "ROU": 0.4, "ESP": 0.3, "POR": 0.4, "SAM": 0.75, "TGA": 0.65,
    "USA": 0.4, "CAN": 0.35, "URU": 0.3, "CHI": 0.2, "NAM": 0.25,
    "HKG": 0.12, "ZIM": 0.15, "BAR": 1.0,
    # The second tier of the Rugby Europe Championship.
    "SUI": 0.3, "GER": 0.3, "POL": 0.25,
    "NED": 0.3, "BEL": 0.3, "RUS": 0.3,
}
DEFAULT_UNION_STRENGTH = 0.4

# The same for a league, whose players are ranked among each other as well. The
# Premiership, the Top 14 and the URC have the same mean Elo, and whoever changes between
# them or comes from Super Rugby is rated alike before and after. Below them, the champion
# of Pro D2 finishes last in the Top 14 (2024, 2025, 2026). The Currie Cup is played by the
# reserves of the URC clubs, and the best clubs of Japan lose clearly to Super Rugby ones.
LEAGUE_STRENGTH: Dict[str, float] = {"pro_d2": 0.8, "currie_cup": 0.8, "georgia_rugby": 0.8, "japan_league_one": 0.85}

# What a player of the weakest imaginable union keeps of his abilities.
_LEAST_SHARE_KEPT = 0.70

Evidence = Dict[str, float]  # statistic -> value per match, NaN when unknown
_UNKNOWN = float("nan")


def scale_to_union_strength(attrs: Attributes, strength: float) -> Attributes:
    """Lowers every ability of a weaker union's player by the same share.
    Versatility says how he adapts, not how good he is, and stays."""
    if strength >= 1.0:
        return attrs
    kept = _LEAST_SHARE_KEPT + (1 - _LEAST_SHARE_KEPT) * strength
    return Attributes(**{
        f.name: getattr(attrs, f.name) * (1 if f.name == "versatility" else kept) for f in fields(attrs)
    }).clamp()


def evidence_of(stats: Mapping, matches: float) -> Evidence:
    """What the totals over `matches` matches say about a player. Always the
    higher the better."""
    def total(column: str) -> float:
        value = stats.get(column)
        return 0.0 if value is None or value != value else float(value)

    def share_of(part: float, whole: float) -> float:
        return part / whole if whole else _UNKNOWN

    def per_match(value: float) -> float:
        return value / max(1, matches)

    tackles, touches = total("tackles_made"), total("carries") + total("passes")
    return {
        "matches": matches,  # a coach picks his best players most often
        "tackle success": share_of(tackles, tackles + total("tackles_missed")),
        "dominant tackles": per_match(total("dominant_tackles")),
        "turnovers won": per_match(total("turnovers_won")),
        "work": per_match(tackles + total("carries")),
        "carries": per_match(total("carries")),
        "metres": per_match(total("metres_carried")),
        "line breaks": per_match(total("line_breaks")),
        "defenders beaten": per_match(total("defenders_beaten")),
        "offloads": per_match(total("offloads")),
        "passes": per_match(total("passes")),
        "ball kept": share_of(-total("turnovers_lost"), touches),
        "kicks": per_match(total("kicks")),
        "lineouts won": per_match(total("lineouts_won")),
        "throws won": share_of(total("throws_won"), total("total_lineouts")),
        "clean record": -per_match(total("penalties_conceded") + 5 * total("yellow_cards") + 15 * total("red_cards")),
        "weight": total("weight_kg") or _UNKNOWN,
    }


_ABILITY_SHOWS_IN: Dict[str, Tuple[str, ...]] = {
    "pace": ("line breaks",),
    "acceleration": ("line breaks",),
    "strength": ("weight", "dominant tackles", "carries"),
    "fitness": ("work",),
    "agility": ("line breaks", "defenders beaten"),
    "tackling": ("tackle success",),
    "tackle_technique": ("dominant tackles", "turnovers won"),
    "aerial": ("metres",),  # of a back: mostly kicks that he caught and brought back
    # Scrums aren't counted at all. A heavy front row that gives few penalties
    # away and keeps being picked is the nearest there is.
    "scrummaging": ("weight", "clean record", "matches"),
    "lineout_jumping": ("lineouts won",),
    "lineout_throwing": ("throws won",),
    "handling": ("ball kept",),
    "passing": ("passes", "ball kept"),
    "offload": ("offloads",),
    "footwork": ("defenders beaten",),
    "kicking_game": ("kicks",),
    "game_intelligence": ("matches", "tackle success", "ball kept"),
    "positioning": ("matches", "tackle success"),
    "leadership": ("matches",),
    "discipline": ("clean record",),
    "composure": ("ball kept", "clean record"),
}
_LINEOUT_JUMPERS = {
    Position.LOCK_1, Position.LOCK_2, Position.BLINDSIDE_FLANKER, Position.OPENSIDE_FLANKER, Position.NUMBER_8}

# A goal kicker is rated by his kicks, whatever his position: goals per match
# and success rate of a poor and of an excellent one.
_KICKER_GOALS = (0.5, 3.0)
_KICKER_SUCCESS = (0.65, 0.90)
_KICKER_RATINGS = (58, 95)


def map_stats_to_attributes(stats: Mapping, matches: float, position: Position,
                            peers: Mapping[str, List[float]], proven_in: float = 0, head_start: float = 0) -> Attributes:
    """`stats` are totals over `matches` matches, `peers` the evidence of
    everybody at `position` (`peer_evidence`). `proven_in` is the number of
    matches the numbers really rest on, if that isn't `matches`. `head_start`
    is what even the weakest of the peers is above a league's weakest."""
    evidence = evidence_of(stats, matches)
    proof = proven_in or matches

    def share(*statistics: str) -> float:
        ranks = [_rank(evidence[s], peers.get(s, ())) for s in statistics]
        rank = (sum(ranks) / len(ranks) * proof + UNPROVEN * _MATCHES_TO_PROVE) / (proof + _MATCHES_TO_PROVE)
        return head_start + (1 - head_start) * rank

    # Nobody let him kick at goal, and the more matches the clearer that is.
    abilities = attributes_at(position, UNPROVEN * _MATCHES_TO_PROVE / (proof + _MATCHES_TO_PROVE)).as_dict()
    abilities["versatility"] = attributes_at(position, 0.5).versatility
    for ability, statistics in _ABILITY_SHOWS_IN.items():
        if ability == "aerial" and position in _LINEOUT_JUMPERS:
            statistics = ("lineouts won",)
        abilities[ability] = rating(ability, position, share(*statistics))
    kicker = _goal_kicking(stats, matches)
    if kicker:
        abilities["goal_kicking"] = abilities["place_kicking_range"] = kicker
        abilities["composure"] = (abilities["composure"] + kicker) / 2
    return Attributes(**{ability: round(value) for ability, value in abilities.items()}).clamp()


def _goal_kicking(stats: Mapping, matches: float) -> float:
    """0 for somebody who isn't a goal kicker."""
    goals = sum(stats.get(column) or 0 for column in ("conversion_goals", "penalty_goals")) / max(1, matches)
    if not goals >= _KICKER_GOALS[0]:
        return 0
    success = stats.get("kick_percent_success")
    known = success is not None and success == success and success > 0
    share = (_place(goals, *_KICKER_GOALS) + 2 * (_place(success, *_KICKER_SUCCESS) if known else 0.5)) / 3
    return _KICKER_RATINGS[0] + share * (_KICKER_RATINGS[1] - _KICKER_RATINGS[0])


def _place(value: float, low: float, high: float) -> float:
    return min(1.0, max(0.0, (value - low) / (high - low)))


def _rank(value: float, peers: List[float]) -> float:
    """The share of `peers` (in ascending order) who are worse. Equal ones
    count half: where nobody has anything to show, everybody is average."""
    if value != value or len(peers) < MIN_PEER_SAMPLE:
        return 0.5
    return (bisect_left(peers, value) + bisect_right(peers, value)) / 2 / len(peers)


def peer_evidence(players: Iterable[Tuple[Mapping, float]]) -> Dict[str, List[float]]:
    """{statistic: the values of all `players`, ascending} for `_rank`."""
    everybody = [evidence_of(stats, matches) for stats, matches in players]
    return {
        statistic: sorted(e[statistic] for e in everybody if e[statistic] == e[statistic]) for statistic in everybody[0]
    } if everybody else {}
