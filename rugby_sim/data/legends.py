"""Hall of Fame "legend" players - era-specific, and kept deliberately
separate from the real national-team `POOLS` registry.

Two tiers:
- `CURATED_LEGENDS` (~30): hand-tuned `Attributes` from real-world
  reputation/playing style, `data_source="manual"` - the original
  Jonah Lomu '97 / John Smit '08-style entries.
- `get_all_legends()` (~125 total): the above PLUS every other resolvable
  member of Wikipedia's "Category:World Rugby Hall of Fame inductees"
  (190 members total; the rest are filtered out automatically because
  they're not individual player biographies - teams, tours, institutions,
  non-playing administrators - or their infobox didn't have a parseable
  position/nation). Each of those extra entries has its position/nation/
  era parsed straight from that person's own Wikipedia infobox (see
  `rugby_sim/data/sources/hof_scraper.py`) - real - but a generic
  position-archetype rating, not a scouted one, `data_source="hof_archetype"`.
  This is network-heavy on first call (~190 page fetches); results are
  disk-cached, so later calls (even in a new process) are instant.

By design, legends are NOT part of any `POOLS[code]` union pool and will
never get pulled in by "by nation" team drafting or a real-tournament
replay - they only show up where a team is built from a free/custom pool
mix (see `rugby_sim/interactive_cli.py`'s "LEG" pseudo-code). Nothing stops
you from drafting an all-time XV, but it has to be a deliberate choice.
"""

from __future__ import annotations

from dataclasses import replace
from typing import List, Optional

from ..models.attributes import Attributes
from ..models.player import Player
from ..models.position import Position


CURATED_LEGENDS_BACKFILL_DAMPING = 0.15


def _backfill_from_known_rating(p: Player) -> Player:
    """`CURATED_LEGENDS` entries are hand-tuned but only set the handful of
    fields their notes actually justify (e.g. Richie McCaw's entry never
    mentions footwork/agility) - every other field silently sits at
    `Attributes`' bare default of 50, exactly the same gap found in
    `EA_RATED_PLAYERS`/the HOF-archetype tier, just for a different reason
    (deliberate hand-curation scope, not missing source data). Left
    entirely unfilled, the spatial engine (which reads fields like
    `agility`/`footwork`/`handling` directly and in isolation, not through
    an aggregate rating) sees these as a flat, artificially weak 50 even
    for a Hall of Fame player, which is the dominant cause of the
    Legends-vs-Dream-Team spatial blowout, confirmed during a recent
    calibration pass.

    The "known rating" to backfill from must be `rating_at(natural_position)`
    - the project's own calibrated, position-weighted formula - NOT a mean
    of only the fields the entry happened to specify. A hand-curated entry
    only lists a player's STANDOUT strengths (e.g. Lomu's pace=96/strength=97),
    so averaging just those cherry-picked high numbers massively overstates
    the player's real all-round quality and would make every backfilled
    field (including ones that should be mediocre) implausibly high -
    confirmed empirically: an earlier version of this function that did
    exactly that flipped the Legends-vs-Dream-Team spatial blowout from
    ~0-100 the other way to ~150-10 Legends, an equally unrealistic result.
    `rating_at()` dilutes the specified strengths across the full,
    position-weighted attribute set (the same formula `match_engine.py`
    already uses and that this project's own measurements show rates
    Legends sensibly, not inflated) - a much better backfill target than
    a cherry-picked mean, but a SECOND, independently-confirmed empirical
    finding from that same calibration pass (2026-12-22) is that filling every unset
    field at the FULL `rating_at()` value still overcorrects (same ~92-173
    direction, just less extreme), because a real player's unscouted
    fields are realistically closer to average than to their own peak
    rating - most Hall of Famers are NOT elite at literally everything.
    `fill_missing_from_overall`'s `damping=CURATED_LEGENDS_BACKFILL_DAMPING`
    (0.4) blends the fill 40% of the way from the bare default toward
    `rating_at()` instead of filling it there outright, which keeps that
    believable unevenness while still closing most of the flat-50 gap."""
    overall = round(p.rating_at(p.natural_position))
    filled = p.attributes.fill_missing_from_overall(
        overall, p.name, damping=CURATED_LEGENDS_BACKFILL_DAMPING
    )
    return replace(p, attributes=filled)


CURATED_LEGENDS: List[Player] = [
    Player("Jonah Lomu", "New Zealand", Position.RIGHT_WING,
           Attributes(pace=96, strength=97, footwork=80, aerial=72, tackling=70,
                      handling=70, offload=74, agility=78, fitness=84, versatility=55),
           era="'97", notes="World Rugby Hall of Fame. 1995/97 peak Lomu - the archetypal "
           "'what if' piece.", data_source="manual"),
    Player("John Smit", "South Africa", Position.HOOKER,
           Attributes(scrummaging=88, lineout_throwing=80, strength=86, tackling=78,
                      leadership=92, game_intelligence=80, fitness=78, versatility=45),
           era="'08", notes="World Rugby Hall of Fame. Captained South Africa to the "
           "2007 World Cup; later moved to tighthead.", data_source="manual"),
    Player("Richie McCaw", "New Zealand", Position.OPENSIDE_FLANKER,
           Attributes(tackling=95, fitness=94, tackle_technique=94, game_intelligence=92,
                      leadership=94, pace=74, versatility=50),
           era="'15", notes="World Rugby Hall of Fame. Two-time World Cup winning captain.",
           data_source="manual"),
    Player("Dan Carter", "New Zealand", Position.FLY_HALF,
           Attributes(kicking_game=94, goal_kicking=93, game_intelligence=92, passing=90,
                      composure=92, handling=88, pace=76, versatility=45),
           era="'15", notes="World Rugby Hall of Fame. Widely rated the best fly-half "
           "of his generation.", data_source="manual"),
    Player("Brian O'Driscoll", "Ireland", Position.OUTSIDE_CENTRE,
           Attributes(pace=84, footwork=90, tackling=84, game_intelligence=90, offload=82,
                      passing=82, versatility=50), era="'09",
           notes="World Rugby Hall of Fame. Lions and Ireland captain, 2009 Grand Slam.",
           data_source="manual"),
    Player("Jonny Wilkinson", "England", Position.FLY_HALF,
           Attributes(kicking_game=92, goal_kicking=96, composure=95, tackling=76,
                      game_intelligence=88, handling=82, versatility=40), era="'03",
           notes="World Rugby Hall of Fame. 2003 World Cup-winning drop goal.",
           data_source="manual"),
    Player("Martin Johnson", "England", Position.LOCK_1,
           Attributes(lineout_jumping=86, strength=90, tackling=84, scrummaging=84,
                      leadership=94, fitness=76, versatility=35), era="'03",
           notes="World Rugby Hall of Fame. 2003 World Cup-winning captain.",
           data_source="manual"),
    Player("Lawrence Dallaglio", "England", Position.NUMBER_8,
           Attributes(strength=88, tackling=86, fitness=84, handling=76, offload=72,
                      game_intelligence=80, versatility=40), era="'03",
           notes="World Rugby Hall of Fame. 2003 World Cup winner.", data_source="manual"),
    Player("Jason Leonard", "England", Position.LOOSEHEAD_PROP,
           Attributes(scrummaging=88, strength=84, fitness=78, tackling=72, discipline=82,
                      versatility=45), era="'03",
           notes="World Rugby Hall of Fame. Most-capped England prop of his era.",
           data_source="manual"),
    Player("Gareth Edwards", "Wales", Position.SCRUM_HALF,
           Attributes(passing=94, pace=88, game_intelligence=90, kicking_game=78,
                      handling=90, composure=86, versatility=40), era="'73",
           notes="World Rugby Hall of Fame. Often named the greatest player ever to "
           "play the game.", data_source="manual"),
    Player("Barry John", "Wales", Position.FLY_HALF,
           Attributes(kicking_game=88, game_intelligence=90, passing=84, composure=90,
                      footwork=82, versatility=35), era="'71",
           notes="World Rugby Hall of Fame. 'The King' - 1971 Lions tour.",
           data_source="manual"),
    Player("J. P. R. Williams", "Wales", Position.FULLBACK,
           Attributes(tackling=86, aerial=78, pace=78, composure=84, footwork=76,
                      game_intelligence=80, versatility=35), era="'71",
           notes="World Rugby Hall of Fame. Pioneering attacking fullback.",
           data_source="manual"),
    Player("Shane Williams", "Wales", Position.LEFT_WING,
           Attributes(pace=90, footwork=96, agility=94, aerial=58, tackling=62,
                      offload=72, versatility=40), era="'08",
           notes="World Rugby Hall of Fame. 2008 World Rugby Player of the Year.",
           data_source="manual"),
    Player("Serge Blanco", "France", Position.FULLBACK,
           Attributes(pace=86, footwork=88, aerial=76, kicking_game=78, composure=86,
                      game_intelligence=86, versatility=45), era="'87",
           notes="World Rugby Hall of Fame. Attacking fullback icon of the 1980s.",
           data_source="manual"),
    Player("Philippe Sella", "France", Position.INSIDE_CENTRE,
           Attributes(strength=82, tackling=84, passing=80, game_intelligence=86,
                      pace=78, offload=74, versatility=40), era="'91",
           notes="World Rugby Hall of Fame. Most-capped centre of his generation.",
           data_source="manual"),
    Player("Jean-Pierre Rives", "France", Position.BLINDSIDE_FLANKER,
           Attributes(tackling=88, fitness=86, tackle_technique=84, leadership=86,
                      game_intelligence=80, versatility=45), era="'81",
           notes="World Rugby Hall of Fame. Iconic blond-haired French captain.",
           data_source="manual"),
    Player("David Campese", "Australia", Position.RIGHT_WING,
           Attributes(pace=90, footwork=92, aerial=62, offload=80, agility=88,
                      game_intelligence=82, versatility=45), era="'91",
           notes="World Rugby Hall of Fame. 1991 World Cup winner, maverick finisher.",
           data_source="manual"),
    Player("Tim Horan", "Australia", Position.INSIDE_CENTRE,
           Attributes(tackling=86, strength=78, passing=80, game_intelligence=88,
                      pace=76, offload=76, versatility=45), era="'99",
           notes="World Rugby Hall of Fame. Two-time World Cup winner (1991, 1999).",
           data_source="manual"),
    Player("George Gregan", "Australia", Position.SCRUM_HALF,
           Attributes(passing=86, game_intelligence=88, tackling=76, kicking_game=72,
                      composure=88, pace=74, versatility=35), era="'99",
           notes="World Rugby Hall of Fame. Most-capped scrum-half of his era.",
           data_source="manual"),
    Player("Naas Botha", "South Africa", Position.FLY_HALF,
           Attributes(kicking_game=90, goal_kicking=92, game_intelligence=84,
                      composure=88, passing=74, versatility=30), era="'92",
           notes="World Rugby Hall of Fame. Prolific goal-kicker of the apartheid-era "
           "Springboks.", data_source="manual"),
    Player("Danie Gerber", "South Africa", Position.OUTSIDE_CENTRE,
           Attributes(pace=84, strength=78, footwork=84, tackling=78, game_intelligence=84,
                      offload=72, versatility=40), era="'92",
           notes="World Rugby Hall of Fame. Regarded as South Africa's finest-ever centre.",
           data_source="manual"),
    Player("Frik du Preez", "South Africa", Position.LOCK_2,
           Attributes(lineout_jumping=82, strength=88, tackling=80, scrummaging=80,
                      fitness=78, aerial=72, versatility=40), era="'70",
           notes="World Rugby Hall of Fame. 1960s-70s Springbok great, athletic lock.",
           data_source="manual"),
    Player("Bryan Habana", "South Africa", Position.RIGHT_WING,
           Attributes(pace=94, footwork=78, aerial=66, tackling=68, agility=84,
                      versatility=35), era="'07",
           notes="World Rugby Hall of Fame. 2007 World Cup winner, 2007 World Rugby "
           "Player of the Year.", data_source="manual"),
    Player("Joost van der Westhuizen", "South Africa", Position.SCRUM_HALF,
           Attributes(passing=84, strength=78, tackling=82, pace=80, game_intelligence=84,
                      kicking_game=70, versatility=35), era="'95",
           notes="World Rugby Hall of Fame. 1995 World Cup winner, powerful box-kicking "
           "scrum-half.", data_source="manual"),
    Player("Zinzan Brooke", "New Zealand", Position.NUMBER_8,
           Attributes(strength=84, handling=82, kicking_game=68, tackling=82, offload=80,
                      game_intelligence=84, versatility=40), era="'95",
           notes="World Rugby Hall of Fame. Famed for drop goals from a number 8.",
           data_source="manual"),
    Player("Michael Jones", "New Zealand", Position.OPENSIDE_FLANKER,
           Attributes(tackling=90, fitness=90, pace=80, tackle_technique=88,
                      game_intelligence=84, versatility=40), era="'95",
           notes="World Rugby Hall of Fame. Regarded as one of the first truly modern "
           "opensides.", data_source="manual"),
    Player("Colin Meads", "New Zealand", Position.LOCK_1,
           Attributes(strength=90, tackling=86, lineout_jumping=76, scrummaging=82,
                      fitness=82, leadership=84, versatility=35), era="'67",
           notes="World Rugby Hall of Fame. 'Pinetree' - an all-time All Blacks great "
           "of the 1960s.", data_source="manual"),
    Player("Agustin Pichot", "Argentina", Position.SCRUM_HALF,
           Attributes(passing=82, game_intelligence=86, tackling=74, pace=74,
                      leadership=88, kicking_game=68, versatility=35), era="'07",
           notes="World Rugby Hall of Fame. Captained Los Pumas to third at the 2007 "
           "World Cup.", data_source="manual"),
    Player("Hugo Porta", "Argentina", Position.FLY_HALF,
           Attributes(kicking_game=88, goal_kicking=86, game_intelligence=86,
                      composure=86, passing=72, versatility=30), era="'85",
           notes="World Rugby Hall of Fame. The first great Argentine rugby star.",
           data_source="manual"),
    Player("Diego Dominguez", "Italy", Position.FLY_HALF,
           Attributes(kicking_game=86, goal_kicking=90, game_intelligence=82,
                      composure=84, passing=74, versatility=30), era="'99",
           notes="World Rugby Hall of Fame. Prolific point-scorer for Italy.",
           data_source="manual"),
    Player("Keith Wood", "Ireland", Position.HOOKER,
           Attributes(scrummaging=80, lineout_throwing=74, tackling=82, handling=78,
                      strength=82, leadership=84, offload=70, versatility=45), era="'01",
           notes="World Rugby Hall of Fame. Dynamic, ball-carrying hooker and Lions "
           "captain.", data_source="manual"),
    Player("Willie John McBride", "Ireland", Position.LOCK_1,
           Attributes(strength=86, tackling=82, lineout_jumping=68, scrummaging=78,
                      leadership=90, fitness=76, versatility=35), era="'74",
           notes="World Rugby Hall of Fame. Led the unbeaten 1974 Lions to South Africa.",
           data_source="manual"),
    Player("Os du Randt", "South Africa", Position.LOOSEHEAD_PROP,
           Attributes(scrummaging=92, strength=92, fitness=78, tackling=70, discipline=78,
                      versatility=30), era="'95",
           notes="World Rugby Hall of Fame. Won the World Cup in 1995 and again in 2007, "
           "a 12-year span bridging two eras - regarded as one of South Africa's greatest "
           "-ever scrummaging props.", data_source="manual"),
    Player("Sean Fitzpatrick", "New Zealand", Position.HOOKER,
           Attributes(scrummaging=86, lineout_throwing=82, strength=84, tackling=80,
                      leadership=90, game_intelligence=86, fitness=82, versatility=40),
           era="'95", notes="World Rugby Hall of Fame. Captained the All Blacks at the "
           "1995 World Cup; one of the most capped and decorated hookers in rugby history.",
           data_source="manual"),
    Player("Francois Pienaar", "South Africa", Position.BLINDSIDE_FLANKER,
           Attributes(tackling=82, fitness=84, tackle_technique=80, leadership=94,
                      game_intelligence=82, strength=78, versatility=40), era="'95",
           notes="World Rugby Hall of Fame. Captained South Africa to the 1995 World "
           "Cup - the iconic Mandela-jersey final remains rugby's defining image.",
           data_source="manual"),
    Player("Gavin Hastings", "Scotland", Position.FULLBACK,
           Attributes(kicking_game=88, goal_kicking=92, aerial=80, composure=86,
                      tackling=76, game_intelligence=82, versatility=30), era="'95",
           notes="World Rugby Hall of Fame. Captained Scotland at the 1995 World Cup; "
           "one of the era's most prolific goal-kicking fullbacks.", data_source="manual"),
]

# A first, UNDAMPED `CURATED_LEGENDS = [_backfill_from_known_rating(p)
# ...]` pass was tried and reverted here - filling every missing field at
# the full `rating_at()` value flipped the Legends-vs-Dream-Team spatial
# blowout to the OPPOSITE extreme (Legends 92-173 vs Dream Team's 0-9)
# rather than closing the gap, because a player uniformly that strong
# across every unscouted field is still unrealistic even when `overall`
# itself is a sensibly-diluted rating, not a cherry-picked one. Re-applied
# (2026-12-22) with `fill_missing_from_overall`'s `damping=
# CURATED_LEGENDS_BACKFILL_DAMPING` (0.4, see `_backfill_from_known_rating`'s
# docstring) - verified multi-seed before/after score-range numbers from
# this change are in the engine's own calibration history.
CURATED_LEGENDS = [_backfill_from_known_rating(p) for p in CURATED_LEGENDS]

# `EA_RATED_PLAYERS` - a small, SEPARATE list from `CURATED_LEGENDS`, sourced
# from a real, live-fetched ruck.co.uk article: "Rugby 08 top 10 player
# ratings included some major surprises"
# (https://www.ruck.co.uk/rugby-08-top-10-player-ratings-included-some-major-surprises/,
# confirmed live 2026-11-19, a single page - no further pagination/sibling
# pages with additional named ratings were found). The full top 10 as
# published: Jonny Wilkinson 99, Shane Williams 99, Brian O'Driscoll 99,
# Richie McCaw 98, Schalk Burger 98, Gavin Henson 98, Dan Carter 98, Percy
# Montgomery 97, Bryan Habana 97, Lawrence Dallaglio 96.
#
# EA's "overall" is one coarse 0-100 number, not a sub-attribute breakdown,
# so each entry's `Attributes` is derived mechanically from that position's
# `wikipedia_squad._ARCHETYPES` baseline, scaled by
# `scale = 1 + (ea_overall - 77) / 100` (clamped to [0.9, 1.3]) - "77 =
# average pro" is a modder/community-sourced reference point for this
# specific game (TheRugbyForum), not an EA-published constant; this is a
# documented heuristic conversion, not a precise recreation of EA's own
# (never published) attribute breakdown.
#
# Several of these names (Wilkinson, O'Driscoll, Williams, Carter, Habana,
# Dallaglio, McCaw) already have independent, hand-tuned entries in
# `CURATED_LEGENDS` - those win on a name collision (`_cross_reference_attributes`
# checks `CURATED_LEGENDS` before `EA_RATED_PLAYERS`), so this list is kept
# complete/documentary even though only Schalk Burger, Gavin Henson and
# Percy Montgomery would ever actually resolve through this tier in practice.
def _ea_scale(ea_overall: int) -> float:
    return max(0.9, min(1.3, 1 + (ea_overall - 77) / 100))


def _ea_scaled_attributes(position: Position, ea_overall: int, full_name: str = "") -> Attributes:
    from .sources.wikipedia_squad import _ARCHETYPES

    scale = _ea_scale(ea_overall)
    base = _ARCHETYPES.get(position, {})
    scaled = {k: round(v * scale) for k, v in base.items()}
    # `ea_overall` for this tier is itself a cherry-picked "top 10 Rugby 08
    # rating" (96-99), so an UNDAMPED `fill_missing_from_overall(ea_overall, ...)`
    # here would make an already-elite player uniformly maxed-out everywhere
    # rather than realistically strong-in-some-areas - the same overcorrection
    # found (and fixed with a damped fill) for `CURATED_LEGENDS`, see
    # `_backfill_from_known_rating`'s docstring. Damped at the same
    # `CURATED_LEGENDS_BACKFILL_DAMPING` (0.15) for consistency, so any
    # unscouted field still only moves modestly toward `ea_overall` rather
    # than sitting at a flat, artificial 50. All 10 current `EA_RATED_PLAYERS`
    # entries resolve through the richer `rugby08_dataset` lookup above in
    # practice (Phase 7.13), so this scalar-archetype path is a dead-end
    # safety net today and this change has no effect on the current roster -
    # kept consistent in case a future entry ever does reach it.
    filled = Attributes(**scaled).clamp().fill_missing_from_overall(
        ea_overall, full_name or str(position), damping=CURATED_LEGENDS_BACKFILL_DAMPING
    )
    return filled


def _ea_or_rugby08_attributes(position: Position, ea_overall: int, full_name: str,
                               nation: str) -> Attributes:
    """Prefer the richer, individually-rated `rugby08_dataset` record for this
    exact player (16 real per-attribute ratings) over the coarse single-
    scalar `_ea_scaled_attributes` conversion, which only overrides
    `footwork`/`agility` for wings/outside-centre and otherwise silently
    leaves every other position's non-archetype fields (e.g. `agility`,
    `footwork`, `handling` for a flanker/lock/prop/fly-half) at the bare
    `Attributes` dataclass default of 50 - a real, dangerous gap once a
    consumer (the spatial engine) reads those fields directly instead of
    only the aggregate `rating_at()` score. Falls back to the scalar
    conversion only if this exact name truly isn't in `rugby08_dataset`."""
    from .sources.rugby08_dataset import rugby08_attributes

    r08_attrs = rugby08_attributes(position, full_name, nation=nation)
    if r08_attrs is not None:
        return r08_attrs
    return _ea_scaled_attributes(position, ea_overall, full_name)


EA_RATED_PLAYERS: List[Player] = [
    Player("Jonny Wilkinson", "England", Position.FLY_HALF,
           _ea_or_rugby08_attributes(Position.FLY_HALF, 99, "Jonny Wilkinson", "England"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 99 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Shane Williams", "Wales", Position.LEFT_WING,
           _ea_or_rugby08_attributes(Position.LEFT_WING, 99, "Shane Williams", "Wales"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 99 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Brian O'Driscoll", "Ireland", Position.OUTSIDE_CENTRE,
           _ea_or_rugby08_attributes(Position.OUTSIDE_CENTRE, 99, "Brian O'Driscoll", "Ireland"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 99 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Richie McCaw", "New Zealand", Position.OPENSIDE_FLANKER,
           _ea_or_rugby08_attributes(Position.OPENSIDE_FLANKER, 98, "Richie McCaw", "New Zealand"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 98 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Schalk Burger", "South Africa", Position.BLINDSIDE_FLANKER,
           _ea_or_rugby08_attributes(Position.BLINDSIDE_FLANKER, 98, "Schalk Burger", "South Africa"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 98 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Gavin Henson", "Wales", Position.INSIDE_CENTRE,
           _ea_or_rugby08_attributes(Position.INSIDE_CENTRE, 98, "Gavin Henson", "Wales"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 98 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Dan Carter", "New Zealand", Position.FLY_HALF,
           _ea_or_rugby08_attributes(Position.FLY_HALF, 98, "Dan Carter", "New Zealand"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 98 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Percy Montgomery", "South Africa", Position.FULLBACK,
           _ea_or_rugby08_attributes(Position.FULLBACK, 97, "Percy Montgomery", "South Africa"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 97 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Bryan Habana", "South Africa", Position.RIGHT_WING,
           _ea_or_rugby08_attributes(Position.RIGHT_WING, 97, "Bryan Habana", "South Africa"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 97 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
    Player("Lawrence Dallaglio", "England", Position.NUMBER_8,
           _ea_or_rugby08_attributes(Position.NUMBER_8, 96, "Lawrence Dallaglio", "England"),
           era="'08",
           notes="Rugby 08 (EA Sports) in-game rating: 96 overall - ruck.co.uk "
           "'Rugby 08 top 10 player ratings'.", data_source="ea_rugby08_rating"),
]

# Backwards-compatible name (this used to be the whole list).
LEGENDS = CURATED_LEGENDS

_full_cache: Optional[List[Player]] = None


def get_all_legends(force_refresh: bool = False) -> List[Player]:
    """`CURATED_LEGENDS` plus every other resolvable Hall of Fame member
    (see module docstring). A curated entry always wins over its scraped
    counterpart on a name collision, since it has a hand-tuned rating."""
    global _full_cache
    if _full_cache is not None and not force_refresh:
        return _full_cache

    from .sources.hof_scraper import build_all_hof_legends

    curated_names = {p.name.strip().lower() for p in CURATED_LEGENDS}
    scraped = build_all_hof_legends()
    merged = list(CURATED_LEGENDS)
    for player in scraped:
        if player.name.strip().lower() in curated_names:
            continue
        merged.append(player)

    _full_cache = merged
    return merged
