"""Hall of Fame players, each at his best.

- `CURATED_LEGENDS`: about 30, rated by hand for what they were known for
  (`data_source="manual"`), such as Jonah Lomu '97 and John Smit '08.
- `get_all_legends()`: those and every other player in Wikipedia's category
  "World Rugby Hall of Fame inductees" (`sources/hof_scraper.py`). Position,
  nation and era come from his page; he is rated as a very good player of his
  position (`data_source="hof_archetype"`).

Legends belong to no union's pool, so no nation gets them by itself. They are
there wherever a team is put together from any players.
"""

from __future__ import annotations

from typing import List, Optional

from ..models.attributes import Attributes
from ..models.player import Player
from ..models.position import Position
from .sources.ability_scale import attributes_at


# Where a legend stands among the professionals of his position in whatever
# his entry below doesn't mention: good, but that isn't what he is known for.
_SHARE_OF_THE_REST = 0.6


def _legend(name: str, nation: str, position: Position, era: str, notes: str, **known_for: int) -> Player:
    abilities = {**attributes_at(position, _SHARE_OF_THE_REST, name).as_dict(), **known_for}
    return Player(name, nation, position, Attributes(**abilities), era=era, notes=notes, data_source="manual")


CURATED_LEGENDS: List[Player] = [
    _legend("Jonah Lomu", "New Zealand", Position.RIGHT_WING, "'97",
            "World Rugby Hall of Fame. 1995/97 peak Lomu - the archetypal 'what if' piece.",
            pace=96, strength=97, footwork=80, aerial=72, tackling=70, handling=70, offload=74, agility=78,
            fitness=84, versatility=55),
    _legend("John Smit", "South Africa", Position.HOOKER, "'08",
            "World Rugby Hall of Fame. Captained South Africa to the 2007 World Cup; later moved to tighthead.",
            scrummaging=88, lineout_throwing=80, strength=86, tackling=78, leadership=92, game_intelligence=80,
            fitness=78, versatility=45),
    _legend("Richie McCaw", "New Zealand", Position.OPENSIDE_FLANKER, "'15",
            "World Rugby Hall of Fame. Two-time World Cup winning captain.",
            tackling=95, fitness=94, tackle_technique=94, game_intelligence=92, leadership=94, pace=74, versatility=50),
    _legend("Dan Carter", "New Zealand", Position.FLY_HALF, "'15",
            "World Rugby Hall of Fame. Widely rated the best fly-half of his generation.",
            kicking_game=94, goal_kicking=93, game_intelligence=92, passing=90, composure=92, handling=88, pace=76,
            versatility=45),
    _legend("Brian O'Driscoll", "Ireland", Position.OUTSIDE_CENTRE, "'09",
            "World Rugby Hall of Fame. Lions and Ireland captain, 2009 Grand Slam.",
            pace=84, footwork=90, tackling=84, game_intelligence=90, offload=82, passing=82, versatility=50),
    _legend("Jonny Wilkinson", "England", Position.FLY_HALF, "'03",
            "World Rugby Hall of Fame. 2003 World Cup-winning drop goal.",
            kicking_game=92, goal_kicking=96, composure=95, tackling=76, game_intelligence=88, handling=82,
            versatility=40),
    _legend("Martin Johnson", "England", Position.LOCK_1, "'03",
            "World Rugby Hall of Fame. 2003 World Cup-winning captain.",
            lineout_jumping=86, strength=90, tackling=84, scrummaging=84, leadership=94, fitness=76, versatility=35),
    _legend("Lawrence Dallaglio", "England", Position.NUMBER_8, "'03",
            "World Rugby Hall of Fame. 2003 World Cup winner.",
            strength=88, tackling=86, fitness=84, handling=76, offload=72, game_intelligence=80, versatility=40),
    _legend("Jason Leonard", "England", Position.LOOSEHEAD_PROP, "'03",
            "World Rugby Hall of Fame. Most-capped England prop of his era.",
            scrummaging=88, strength=84, fitness=78, tackling=72, discipline=82, versatility=45),
    _legend("Gareth Edwards", "Wales", Position.SCRUM_HALF, "'73",
            "World Rugby Hall of Fame. Often named the greatest player ever to play the game.",
            passing=94, pace=88, game_intelligence=90, kicking_game=78, handling=90, composure=86, versatility=40),
    _legend("Barry John", "Wales", Position.FLY_HALF, "'71",
            "World Rugby Hall of Fame. 'The King' - 1971 Lions tour.",
            kicking_game=88, game_intelligence=90, passing=84, composure=90, footwork=82, versatility=35),
    _legend("J. P. R. Williams", "Wales", Position.FULLBACK, "'71",
            "World Rugby Hall of Fame. Pioneering attacking fullback.",
            tackling=86, aerial=78, pace=78, composure=84, footwork=76, game_intelligence=80, versatility=35),
    _legend("Shane Williams", "Wales", Position.LEFT_WING, "'08",
            "World Rugby Hall of Fame. 2008 World Rugby Player of the Year.",
            pace=90, footwork=96, agility=94, aerial=58, tackling=62, offload=72, versatility=40),
    _legend("Serge Blanco", "France", Position.FULLBACK, "'87",
            "World Rugby Hall of Fame. Attacking fullback icon of the 1980s.",
            pace=86, footwork=88, aerial=76, kicking_game=78, composure=86, game_intelligence=86, versatility=45),
    _legend("Philippe Sella", "France", Position.INSIDE_CENTRE, "'91",
            "World Rugby Hall of Fame. Most-capped centre of his generation.",
            strength=82, tackling=84, passing=80, game_intelligence=86, pace=78, offload=74, versatility=40),
    _legend("Jean-Pierre Rives", "France", Position.BLINDSIDE_FLANKER, "'81",
            "World Rugby Hall of Fame. Iconic blond-haired French captain.",
            tackling=88, fitness=86, tackle_technique=84, leadership=86, game_intelligence=80, versatility=45),
    _legend("David Campese", "Australia", Position.RIGHT_WING, "'91",
            "World Rugby Hall of Fame. 1991 World Cup winner, maverick finisher.",
            pace=90, footwork=92, aerial=62, offload=80, agility=88, game_intelligence=82, versatility=45),
    _legend("Tim Horan", "Australia", Position.INSIDE_CENTRE, "'99",
            "World Rugby Hall of Fame. Two-time World Cup winner (1991, 1999).",
            tackling=86, strength=78, passing=80, game_intelligence=88, pace=76, offload=76, versatility=45),
    _legend("George Gregan", "Australia", Position.SCRUM_HALF, "'99",
            "World Rugby Hall of Fame. Most-capped scrum-half of his era.",
            passing=86, game_intelligence=88, tackling=76, kicking_game=72, composure=88, pace=74, versatility=35),
    _legend("Naas Botha", "South Africa", Position.FLY_HALF, "'92",
            "World Rugby Hall of Fame. Prolific goal-kicker of the apartheid-era Springboks.",
            kicking_game=90, goal_kicking=92, game_intelligence=84, composure=88, passing=74, versatility=30),
    _legend("Danie Gerber", "South Africa", Position.OUTSIDE_CENTRE, "'92",
            "World Rugby Hall of Fame. Regarded as South Africa's finest-ever centre.",
            pace=84, strength=78, footwork=84, tackling=78, game_intelligence=84, offload=72, versatility=40),
    _legend("Frik du Preez", "South Africa", Position.LOCK_2, "'70",
            "World Rugby Hall of Fame. 1960s-70s Springbok great, athletic lock.",
            lineout_jumping=82, strength=88, tackling=80, scrummaging=80, fitness=78, aerial=72, versatility=40),
    _legend("Bryan Habana", "South Africa", Position.RIGHT_WING, "'07",
            "World Rugby Hall of Fame. 2007 World Cup winner, 2007 World Rugby Player of the Year.",
            pace=94, footwork=78, aerial=66, tackling=68, agility=84, versatility=35),
    _legend("Joost van der Westhuizen", "South Africa", Position.SCRUM_HALF, "'95",
            "World Rugby Hall of Fame. 1995 World Cup winner, powerful box-kicking scrum-half.",
            passing=84, strength=78, tackling=82, pace=80, game_intelligence=84, kicking_game=70, versatility=35),
    _legend("Zinzan Brooke", "New Zealand", Position.NUMBER_8, "'95",
            "World Rugby Hall of Fame. Famed for drop goals from a number 8.",
            strength=84, handling=82, kicking_game=68, tackling=82, offload=80, game_intelligence=84, versatility=40),
    _legend("Michael Jones", "New Zealand", Position.OPENSIDE_FLANKER, "'95",
            "World Rugby Hall of Fame. Regarded as one of the first truly modern opensides.",
            tackling=90, fitness=90, pace=80, tackle_technique=88, game_intelligence=84, versatility=40),
    _legend("Colin Meads", "New Zealand", Position.LOCK_1, "'67",
            "World Rugby Hall of Fame. 'Pinetree' - an all-time All Blacks great of the 1960s.",
            strength=90, tackling=86, lineout_jumping=76, scrummaging=82, fitness=82, leadership=84, versatility=35),
    _legend("Agustin Pichot", "Argentina", Position.SCRUM_HALF, "'07",
            "World Rugby Hall of Fame. Captained Los Pumas to third at the 2007 World Cup.",
            passing=82, game_intelligence=86, tackling=74, pace=74, leadership=88, kicking_game=68, versatility=35),
    _legend("Hugo Porta", "Argentina", Position.FLY_HALF, "'85",
            "World Rugby Hall of Fame. The first great Argentine rugby star.",
            kicking_game=88, goal_kicking=86, game_intelligence=86, composure=86, passing=72, versatility=30),
    _legend("Diego Dominguez", "Italy", Position.FLY_HALF, "'99",
            "World Rugby Hall of Fame. Prolific point-scorer for Italy.",
            kicking_game=86, goal_kicking=90, game_intelligence=82, composure=84, passing=74, versatility=30),
    _legend("Keith Wood", "Ireland", Position.HOOKER, "'01",
            "World Rugby Hall of Fame. Dynamic, ball-carrying hooker and Lions captain.",
            scrummaging=80, lineout_throwing=74, tackling=82, handling=78, strength=82, leadership=84, offload=70,
            versatility=45),
    _legend("Willie John McBride", "Ireland", Position.LOCK_1, "'74",
            "World Rugby Hall of Fame. Led the unbeaten 1974 Lions to South Africa.",
            strength=86, tackling=82, lineout_jumping=68, scrummaging=78, leadership=90, fitness=76, versatility=35),
    _legend("Os du Randt", "South Africa", Position.LOOSEHEAD_PROP, "'95",
            "World Rugby Hall of Fame. Won the World Cup in 1995 and again in 2007, a 12-year span bridging two eras "
            "- regarded as one of South Africa's greatest -ever scrummaging props.",
            scrummaging=92, strength=92, fitness=78, tackling=70, discipline=78, versatility=30),
    _legend("Sean Fitzpatrick", "New Zealand", Position.HOOKER, "'95",
            "World Rugby Hall of Fame. Captained the All Blacks at the 1995 World Cup; one of the most capped and "
            "decorated hookers in rugby history.",
            scrummaging=86, lineout_throwing=82, strength=84, tackling=80, leadership=90, game_intelligence=86,
            fitness=82, versatility=40),
    _legend("Francois Pienaar", "South Africa", Position.BLINDSIDE_FLANKER, "'95",
            "World Rugby Hall of Fame. Captained South Africa to the 1995 World Cup - the iconic Mandela-jersey final "
            "remains rugby's defining image.",
            tackling=82, fitness=84, tackle_technique=80, leadership=94, game_intelligence=82, strength=78,
            versatility=40),
    _legend("Gavin Hastings", "Scotland", Position.FULLBACK, "'95",
            "World Rugby Hall of Fame. Captained Scotland at the 1995 World Cup; one of the era's most prolific goal- "
            "kicking fullbacks.",
            kicking_game=88, goal_kicking=92, aerial=80, composure=86, tackling=76, game_intelligence=82,
            versatility=30),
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
