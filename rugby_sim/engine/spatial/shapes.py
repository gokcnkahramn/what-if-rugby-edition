"""How the two sides line up: at a ruck, a scrum, a lineout, for a kick-off and for
a kick at goal.

Every place is given as a side sees it: metres across the pitch from the ball, and
metres back from it. "Across" counts towards the side of the pitch where the
attack wants to go (`going`: 1 is towards higher y).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Iterable, List, NamedTuple, Optional, Sequence

from ...models.position import FORWARDS, Position
from .constants import FIELD_Y_MAX, MIDDLE_Y
from .formations import AT_A_LINEOUT, AT_A_RUCK, AT_A_SCRUM, Drawings, Formation, Place, drawn
from .phase import Places
from .pitch import Point, ahead, between, nearer_touchline, own_metres, room, x_at
from .player_agent import PlayerAgent

if TYPE_CHECKING:
    from .team_tactics import TeamPlan

WINGS = (Position.LEFT_WING, Position.RIGHT_WING)
# Nobody stands closer to the touchline than this.
LINE_M = 2.5


class Defence(NamedTuple):
    places: Places
    deep: List[PlayerAgent]  # who waits for a kick, or for somebody who gets through


# -- a ruck, for the side with the ball -------------------------------------------

# A side that likes to kick keeps its backs so much deeper, where they have time for it. One
# that keeps the ball in hand stands flatter.
_DEEPER_TO_KICK = 0.2


def attack_at_a_ruck(side: str, ball: Point, going: int, agents: Iterable[PlayerAgent], plan: TeamPlan) -> Places:
    return _attack(side, ball, going, agents, _with_the_ball(AT_A_RUCK, plan))


def _with_the_ball(drawings: Drawings, plan: TeamPlan) -> Formation:
    return drawn(drawings, plan.attack_shape).deeper(1 + _DEEPER_TO_KICK * plan.kick_tendency)


def _attack(side: str, ball: Point, going: int, agents: Iterable[PlayerAgent], formation: Formation) -> Places:
    agents = list(agents)
    open_wing, other_wing = _wings_by_side(agents, going)
    found: Places = {}
    for agent in agents:
        place = formation.wings[0] if agent is open_wing else formation.wings[1] if agent is other_wing else formation.backs.get(agent.position)
        if place is not None:
            found[agent] = _point(side, ball, going, place, formation.width)
    left = [a for a in agents if a not in found]
    found.update(_nearest_first(left, [_point(side, ball, going, place, formation.width) for place in formation.forwards]))
    return found


def _wings_by_side(agents: Iterable[PlayerAgent], going: int) -> tuple:
    """The wing who is further out on the side where the attack goes, and the
    other one."""
    wings = sorted((a for a in agents if a.position in WINGS), key=lambda a: a.y * going, reverse=True)
    return (wings + [None, None])[0], (wings + [None, None])[1]


def _point(side: str, ball: Point, going: int, place: Place, width: float) -> Point:
    across, back = place
    space = room(ball[1], going if across > 0 else -going) - LINE_M
    if across > 0:
        across *= min(1.0, max(space, 6.0) / width)
    y = ball[1] + going * across
    return ahead(side, ball[0], -back), between(y, LINE_M, FIELD_Y_MAX - LINE_M)


def _nearest_first(agents: List[PlayerAgent], places: Sequence[Point]) -> Places:
    """The first place goes to whoever is nearest to it, and so on."""
    left, found = list(agents), {}
    for x, y in places:
        if not left:
            break
        agent = min(left, key=lambda a: (a.x - x) ** 2 + (a.y - y) ** 2)
        left.remove(agent)
        found[agent] = (x, y)
    for agent in left:
        found[agent] = agent.point
    return found


# -- the line of the defence --------------------------------------------------------

# The first defender beside the ruck, and how far out the last one stands. More of
# them are where the attack goes, and they stand closer together near the ball.
_FIRST_M, _LAST_M, _CLOSER_NEAR_THE_BALL = 1.4, 38.0, 1.15
# So many stay on the other side, by the room there.
_ON_THE_OTHER_SIDE = ((4, 0), (10, 1), (25, 2), (99, 3))
# How far from the tackle the line waits: behind the last feet, it may not be offside.
_BEHIND_THE_RUCK_M = 3.6
# A blitz stands closer to it and closer together. A drift gives ground and covers the
# whole field, and the further out somebody stands, the further back he waits.
_BLITZ_CLOSER_M, _BLITZ_NARROWER_M, DRIFT_LEANS = 0.8, 5.0, 0.04
# The scrum-half sweeps behind it.
_SWEEPS_M = 9.0
# How far from the ball both wings wait for a box kick.
_WINGS_WAIT_M = 17.0


def defence_line(side: str, ball: Point, going: int, agents: Iterable[PlayerAgent], plan: TeamPlan,
                 back: Optional[float] = None, nobody_within: float = 0.0) -> Defence:
    """`side` defends by its `plan`. `back`: how far the laws keep the line from the ball, if
    it isn't a ruck.
    `nobody_within`: metres on both sides of the ball where others stand already."""
    agents, blitz = list(agents), plan.defensive_style
    deep = _who_waits_deep(side, ball, agents, plan)
    line = [a for a in agents if a not in deep]
    back = _BEHIND_THE_RUCK_M - _BLITZ_CLOSER_M * blitz if back is None else back
    row = _next_to_each_other(line, ball[1], going, _FIRST_M + nobody_within, _LAST_M - _BLITZ_NARROWER_M * blitz)
    places = {agent: (x_at(side, max(own_metres(side, ball[0]) - back - leans(blitz, y - ball[1]), 0.0)), y) for agent, y in row.items()}
    places.update(_deep_places(side, ball, going, deep, plan))
    return Defence(places, deep)


def leans(blitz: float, across: float) -> float:
    """So many metres behind the others somebody stays in a drift who is so far from the ball."""
    return DRIFT_LEANS * max(0.0, -blitz) * abs(across)


def _next_to_each_other(line: List[PlayerAgent], ball_y: float, going: int, first: float, last: float) -> Dict[PlayerAgent, float]:
    """The forwards close to the ball and the backs outside them, both in the order in
    which they stand, so few have to run past somebody else."""
    space = room(ball_y, -going)
    others = min(len(line) // 3, next(count for metres, count in _ON_THE_OTHER_SIDE if space < metres))
    here = len(line) - others
    last = max(first, min(last, room(ball_y, going) - 5.0))
    out = [first + (last - first) * (i / max(1, here - 1)) ** _CLOSER_NEAR_THE_BALL for i in range(here)]
    there = [min(first + 3.5 * i, space - 1.0) for i in range(others)]
    # From the touchline on the other side to the one where the attack goes.
    row = sorted(line, key=lambda a: a.y * going)
    wing = [a for a in row[:1] if others and a.position in WINGS]
    forwards = [a for a in row if a.position in FORWARDS]
    backs = [a for a in row if a.position not in FORWARDS and a not in wing]
    return dict(zip(wing + forwards + backs, [ball_y - going * m for m in reversed(there)] + [ball_y + going * m for m in out]))


# From so many metres to their own line on one wing waits deep, and from so many on both. A
# side that likes to kick expects one back: it is ready so many metres earlier, and the ones
# who wait stand so much deeper.
_ONE_WING_FROM_M, _BOTH_FROM_M, _KICKERS_READY_M, _KICKERS_DEEPER = 35, 65, 8, 0.2


def _who_waits_deep(side: str, ball: Point, agents: List[PlayerAgent], plan: TeamPlan) -> List[PlayerAgent]:
    """The full-back and, right behind the line, the scrum-half. The further the ball is
    from their own line, the likelier is a kick: then the wing away from it waits as
    well, and in the other half both of them."""
    metres = own_metres(side, ball[0])
    if metres < 12:
        return []
    deep = [a for a in agents if a.position in (Position.FULLBACK, Position.SCRUM_HALF)]
    wings = sorted((a for a in agents if a.position in WINGS), key=lambda a: -abs(a.y - ball[1]))
    kicks_from = metres + _KICKERS_READY_M * plan.kick_tendency
    return deep + wings[:0 if kicks_from < _ONE_WING_FROM_M else 1 if kicks_from < _BOTH_FROM_M else 2]


def _deep_places(side: str, ball: Point, going: int, deep: List[PlayerAgent], plan: TeamPlan) -> Places:
    metres = own_metres(side, ball[0])
    places = {a: (x_at(side, max(1.0, metres - _BEHIND_THE_RUCK_M - _SWEEPS_M)), ball[1] + going * 6)
              for a in deep if a.position is Position.SCRUM_HALF}
    furthest = sorted((a for a in deep if a not in places), key=lambda a: a.y)
    x = x_at(side, metres - min(24.0, metres * 0.5) * (1 + _KICKERS_DEEPER * plan.kick_tendency))
    near, far = between(ball[1], 14.0, FIELD_Y_MAX - 14.0), FIELD_Y_MAX - 14.0 if ball[1] < MIDDLE_Y else 14.0
    if len(furthest) == 1:
        places[furthest[0]] = x, between(ball[1] + going * 10, 14.0, FIELD_Y_MAX - 14.0)
    elif len(furthest) == 2:
        places.update({agent: (x, y) for agent, y in zip(furthest, sorted((near, far)))})
    elif furthest:
        # The full-back in the middle, a wing on each side of him and not quite as deep.
        last = [a for a in furthest if a.position not in WINGS] or furthest[1:2]
        wings = [a for a in furthest if a not in last]
        places.update({a: (x, MIDDLE_Y) for a in last})
        closer = x_at(side, metres - _WINGS_WAIT_M)
        places.update({agent: (closer, y) for agent, y in zip(wings, (11.0, FIELD_Y_MAX - 11.0))})
    return places


# -- scrums and lineouts --------------------------------------------------------------

_PACK_IN_A_SCRUM: Dict[Position, Place] = {
    Position.LOOSEHEAD_PROP: (-1.0, 0.6), Position.HOOKER: (0.0, 0.6), Position.TIGHTHEAD_PROP: (1.0, 0.6),
    Position.LOCK_1: (-0.5, 1.7), Position.LOCK_2: (0.5, 1.7), Position.BLINDSIDE_FLANKER: (-1.5, 1.8),
    Position.OPENSIDE_FLANKER: (1.5, 1.8), Position.NUMBER_8: (0.0, 2.8),
}


def _opposite_numbers(side: str, ball: Point, back: float, going: int, others: List[PlayerAgent], plan: TeamPlan, attack: Places) -> Defence:
    """The backs of the side that doesn't have the ball: everybody has the one with his
    own number in front of him, the full-back and the other wing wait behind. Whoever
    has nobody stays near the ball."""
    deep = _who_waits_deep(side, ball, others, plan)
    metres = own_metres(side, ball[0]) - back
    facing = {a.position: point[1] for a, point in attack.items() if a.position not in FORWARDS}
    facing.pop(Position.SCRUM_HALF, None)
    facing[Position.LEFT_WING], facing[Position.RIGHT_WING] = facing.get(Position.RIGHT_WING), facing.get(Position.LEFT_WING)
    places = {}
    for agent in others:
        if agent not in deep:
            y = facing.get(agent.position)
            y = ball[1] + going * 7.0 if y is None else y - going
            places[agent] = x_at(side, max(metres - leans(plan.defensive_style, y - ball[1]), 0.0)), y
    places.update(_deep_places(side, ball, going, deep, plan))
    return Defence(places, deep)


def scrum(side: str, ball: Point, going: int, agents: Iterable[PlayerAgent], plan: TeamPlan, attack: Optional[Places] = None) -> Defence:
    """`side` with its pack bound and its backs in line by their `plan`. `attack`: where the
    others stand if they put the ball in. Then the backs stay 5 m behind the last feet."""
    agents = list(agents)
    pack = {a: _point_at_a_scrum(side, ball, _PACK_IN_A_SCRUM[a.position]) for a in agents if a.position in _PACK_IN_A_SCRUM}
    others = [a for a in agents if a not in pack]
    if attack is None:
        return Defence({**_attack(side, ball, going, others, _with_the_ball(AT_A_SCRUM, plan)), **pack}, [])
    line = _opposite_numbers(side, ball, 8.0, going, others, plan, attack)
    return Defence({**line.places, **pack}, line.deep)


def _point_at_a_scrum(side: str, ball: Point, place: Place) -> Point:
    across, back = place
    return ahead(side, ball[0], -back), ball[1] + across * (1 if side == "home" else -1)


_LINEOUT_STARTS_M, _LINEOUT_GAP_M = 5.5, 1.5


def lineout(side: str, mark: Point, agents: Iterable[PlayerAgent], plan: TeamPlan, attack: Optional[Places] = None) -> Defence:
    """The forwards in line from the touchline, the hooker on it if it is their
    throw, and the backs 10 m behind by their `plan`. `attack`: where the others
    stand if it is theirs."""
    agents = list(agents)
    going = 1 if nearer_touchline(mark[1]) == 0 else -1
    edge = (mark[0], nearer_touchline(mark[1]))
    hooker = [a for a in agents if a.position is Position.HOOKER]
    jumpers = [a for a in agents if a.position in FORWARDS and a not in hooker]
    places = {a: (ahead(side, edge[0], -0.5), edge[1] + going * (_LINEOUT_STARTS_M + i * _LINEOUT_GAP_M))
              for i, a in enumerate(sorted(jumpers, key=lambda a: a.y * going))}
    for agent in hooker:
        places[agent] = (edge[0], edge[1]) if attack is None else (ahead(side, edge[0], -2.0), edge[1] + going * 3.0)
    others = [a for a in agents if a not in places]
    if attack is None:
        for agent, place in _backs_in_line(others, going, _with_the_ball(AT_A_LINEOUT, plan)).items():
            places[agent] = (ahead(side, edge[0], -place[1]), edge[1] + going * place[0])
        return Defence(places, [])
    line = _opposite_numbers(side, (edge[0], edge[1] + going * 4), 10.0, going, others, plan, attack)
    return Defence({**line.places, **places}, line.deep)


def _backs_in_line(backs: List[PlayerAgent], going: int, formation: Formation) -> Dict[PlayerAgent, Place]:
    far, near = _wings_by_side(backs, going)
    return {a: formation.wings[0] if a is far else formation.wings[1] if a is near else formation.backs.get(a.position, (25.0, 14.0)) for a in backs}


# -- kick-offs, drop-outs and kicks at goal ---------------------------------------------

# As metres from their own line, at a kick from halfway, and across the pitch.
_WAIT_FOR_A_KICK_OFF: Dict[Position, Point] = {
    Position.LOOSEHEAD_PROP: (39, 10), Position.HOOKER: (37, 24), Position.TIGHTHEAD_PROP: (39, 60),
    Position.LOCK_1: (28, 13), Position.LOCK_2: (28, 57), Position.BLINDSIDE_FLANKER: (30, 22),
    Position.OPENSIDE_FLANKER: (30, 48), Position.NUMBER_8: (22, 18), Position.SCRUM_HALF: (18, 35),
    Position.FLY_HALF: (20, 52), Position.LEFT_WING: (13, 9), Position.INSIDE_CENTRE: (37, 40),
    Position.OUTSIDE_CENTRE: (31, 35), Position.RIGHT_WING: (13, 61), Position.FULLBACK: (8, 35),
}


def waits_for_a_kick(side: str, start: Point, agents: Iterable[PlayerAgent]) -> Places:
    """Spread out in front of a kick-off or a drop-out."""
    nearer = 50 - own_metres(side, start[0])  # a drop-out is taken closer to the other line
    mirrored = side == "away"
    places = {}
    for agent in agents:
        metres, y = _WAIT_FOR_A_KICK_OFF[agent.position]
        places[agent] = (x_at(side, max(4.0, metres - nearer)), FIELD_Y_MAX - y if mirrored else y)
    return places


def chases_a_kick(side: str, start: Point, kicker: PlayerAgent, agents: Iterable[PlayerAgent]) -> Places:
    """Everybody in a row behind the ball, but for one who stays back."""
    agents = [a for a in agents if a is not kicker]
    back = [a for a in agents if a.position is Position.FULLBACK]
    row = sorted((a for a in agents if a not in back), key=lambda a: a.y)
    places: Places = {kicker: (ahead(side, start[0], -0.5), start[1])}
    for i, agent in enumerate(row):
        places[agent] = ahead(side, start[0], -1.5), 5.0 + i * 60.0 / max(1, len(row) - 1)
    for agent in back:
        places[agent] = x_at(side, max(5.0, own_metres(side, start[0]) - 22)), MIDDLE_Y
    return places


def kick_at_goal(kicker: PlayerAgent, mark: Point, own: Iterable[PlayerAgent], other: Iterable[PlayerAgent]) -> Places:
    """The kicker behind the ball, his side back in its own half, the others under
    their posts."""
    side = kicker.team_side
    places: Places = {kicker: (ahead(side, mark[0], -2.0), mark[1])}
    for i, agent in enumerate(a for a in own if a is not kicker):
        places[agent] = ahead(side, mark[0], -12.0 - i % 3 * 3), between(MIDDLE_Y + (i - 6.5) * 4, 4.0, 66.0)
    for i, agent in enumerate(other):
        places[agent] = x_at(side, 100.5), MIDDLE_Y + (i - 7) * 1.4
    return places
