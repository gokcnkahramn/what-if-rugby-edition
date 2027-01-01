"""Builds the player pool of a club: `pool_builder.py`'s counterpart, on the
same calculation (`match_history.py`, `peer_groups.py`).

Two differences, both on purpose:
- Clubs have no sourced strength of their own as the unions have
  (`attribute_mapping.UNION_STRENGTH`), only the level of their league counts.
- The club's Wikipedia page says who is there today. It lists the new signings
  who haven't played for it yet, and whoever isn't on it any more has left.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from ...models.player import Player, person_key
from ..birth_dates import only_country
from .attribute_mapping import LEAGUE_STRENGTH, map_stats_to_attributes, scale_to_union_strength
from .club_countries import country_of_club
from .club_pages import CLUB_POS_HEADING_MAP, parse_senior_squad
from .club_registry import CLUBS_BY_CODE, LEAGUE_SEASON_MONTHS, ClubEntry
from .kept_on_disk import kept_on_disk
from .known_players import HOW_RATED, rate
from .match_history import SeasonForm, era_label
from .peer_groups import Peers, Squad, club_form, league_peers
from .position_mapping import with_unknown_twin
from .rugby_data_client import fuzzy_match_name
from .wikipedia_squad import fetch_wikitext

DEFAULT_SEASON = "2026"  # the one the Wikipedia pages are about

_SMALLEST_SQUAD = 30
_SMALLEST_FIELDABLE = 25

Listed = Dict[str, str]  # an entry of the Wikipedia page: nat, name, pos, capped


@kept_on_disk
def build_club_pool(code: str, season: str = DEFAULT_SEASON) -> List[Player]:
    """Everybody who played a league match for this club in `season`, or in
    its latest season on record (`peer_groups.club_form`), and hadn't left
    before it began. In the current season, or if they can't fill a match-day
    squad, also whoever else the club's Wikipedia page lists. A second team's
    page lists the first team as well, so it only helps out. `Player.nation` holds the club's name,
    `Player.real_nation` the player's own country."""
    if code not in CLUBS_BY_CODE:
        raise ValueError(f"Unknown club code: {code}")
    club = CLUBS_BY_CODE[code]
    squad, actual_season = club_form(code, season)
    peers = league_peers(club.league, actual_season)
    listed = {entry["name"]: entry for entry in _wikipedia_squad(club)}
    on_the_page = _same_people(squad, listed)
    squad = _without_those_who_left(squad, club, season, on_the_page)

    pool = [
        _club_player(name, form, club, actual_season, peers, on_the_page.get(name))
        for name, form in squad.items()
    ]
    if (season >= DEFAULT_SEASON and not club.first_team) or len(pool) < _SMALLEST_FIELDABLE:
        known = {entry["name"] for entry in on_the_page.values()}
        pool += [
            _listed_player(entry, club, actual_season, peers)
            for name, entry in listed.items() if name not in known and entry["pos"] in CLUB_POS_HEADING_MAP
        ]
    return pool


def _without_those_who_left(squad: Squad, club: ClubEntry, season: str, on_the_page: Dict[str, Listed]) -> Squad:
    """A season's numbers are those of the calendar year, so in most leagues
    they include players who left in the summer before it began. They never
    played for the club again, and its page doesn't list them."""
    if season >= DEFAULT_SEASON and not on_the_page:  # no page, and too early to tell from the matches
        return squad
    over_new_year = {"12", "01"} <= LEAGUE_SEASON_MONTHS[club.league]
    began = season + ("0801" if over_new_year else "0101")
    latest_first = sorted(squad, key=lambda name: squad[name].last_match, reverse=True)
    there = {*latest_first[:_SMALLEST_SQUAD], *on_the_page}
    return {name: form for name, form in squad.items() if name in there or form.last_match >= began}


def _club_player(name: str, form: SeasonForm, club: ClubEntry, season: str, peers: Peers,
                 listed: Optional[Listed]) -> Player:
    attributes = map_stats_to_attributes(
        form.stats, form.matches, form.position, peers.get(form.position, {}), proven_in=form.proven_in)
    return Player(
        name=name, nation=club.name, natural_position=form.position, also_plays=form.positions[1:],
        attributes=scale_to_union_strength(attributes, LEAGUE_STRENGTH.get(club.league, 1.0)),
        era=era_label(season),
        notes=f"{form.matches} appearance(s) for {club.name} in {form.season} (rugbydata-derived club ratings - approximate).",
        data_source="rugbydata_club", real_nation=listed["nat"] if listed else only_country(name), club_country=country_of_club(club),
        last_match=form.last_match,
    )


def _listed_player(entry: Listed, club: ClubEntry, season: str, peers: Peers) -> Player:
    """Somebody from the club's Wikipedia squad without a match for it."""
    position = CLUB_POS_HEADING_MAP[entry["pos"]]
    rating = rate(entry["name"], position, peers=peers.get(position))
    return Player(
        name=entry["name"], nation=club.name, natural_position=position,
        attributes=rating.in_league(LEAGUE_STRENGTH.get(club.league, 1.0)),
        also_plays=with_unknown_twin(position)[1:], era=era_label(season),
        notes=(f"On {club.wiki_page_title}'s current Wikipedia squad, no {season} match for {club.name} on record. "
               + HOW_RATED[rating.source]),
        data_source=f"club_wikipedia_{rating.source}", real_nation=entry["nat"], club_country=country_of_club(club),
    )


def _wikipedia_squad(club: ClubEntry) -> List[Listed]:
    """Name, position and country of everybody on the club's Wikipedia page."""
    wikitext = fetch_wikitext(club.wiki_page_title) if club.wiki_page_title else None
    return parse_senior_squad(wikitext or "")


def _same_people(squad: Squad, listed: Dict[str, Listed]) -> Dict[str, Listed]:
    """Who of the squad is on the page. The two sources don't always spell a
    name the same way, so a nearly identical one counts as well."""
    by_key = {person_key(name): entry for name, entry in listed.items()}
    found = {}
    for name in squad:
        key = person_key(name)
        close = [key] if key in by_key else fuzzy_match_name(key, by_key)
        if close:
            found[name] = by_key[close[0]]
    return found
