"""Single source of truth for domestic club configuration - dataset
team_id/raw team-name, display name, league, and Wikipedia squad page title -
same convention as `union_registry.py` (read that module's own docstring for
the rationale: one registry instead of scattering this across several dicts).

Scope (per the approved "club rugby" plan): the 4 leagues this project
already touches for the uncapped-player pool (`uncapped_pool.py`) -
Premiership Rugby, Top 14, United Rugby Championship, Super Rugby Pacific.
No other league, and no European cross-league competition (Champions Cup/
Challenge Cup), is in scope.

## How every field was found (confirmed live, not guessed)

`competition_id`s and `team_id`s were discovered by live-querying
`rugby_data_client.fetch_season_fixture_index(season)` for several real
seasons (2023-2026) and grouping fixtures by `competition_id`, then reading
off each group's real `home_team`/`away_team`/`*_team_id` columns - the same
method this project already used to discover `INTERNATIONAL_COMPETITIONS`.
A club's `wiki_page_title` was taken directly from
`uncapped_pool.fetch_league_club_names("premiership"/"top14"/"urc")` (which
already parses each league's real, CURRENT-season Wikipedia "Teams" table) and
`uncapped_pool.SUPER_RUGBY_TEAM_TITLES` (Super Rugby Pacific's own existing
title map) - not re-derived from scratch. Each wiki title was then matched to
its dataset `team_id` by real name correspondence (confirmed by eye, e.g.
"Cardiff Rugby" (current Wikipedia title) = dataset's "Cardiff Blues" (an
older sponsor/era name the dataset hasn't relabeled) = team_id `be4fac42`).

Every club below has a real `dataset_team_id` - full team_id coverage was
achieved for all 4 leagues (unlike `union_registry.py`'s Spain/Namibia gaps),
confirmed live: the number of unique team_ids per competition_id in a recent
season matches the real, current league size exactly (Premiership 10,
Top 14 14, URC 16, Super Rugby Pacific 11 - 51 clubs total).

One honest note: `fetch_season_fixture_index("2025")`'s Top 14 fixtures
contained a 15th team_id (`2fd4e8bc`, "Vannes") beyond the 14 real current
Top 14 members the Wikipedia season page lists - because the dataset's
`season="2025"` label spans parts of TWO real seasons (months 01-06 AND
09-12, i.e. the tail of 2024-25 and the start of 2025-26), and Vannes was
relegated out of Top 14 between them. Vannes is deliberately NOT included
below (not a current Top 14 member), same "only currently-in-the-league
clubs" convention `union_registry.py`/`uncapped_pool.py` already follow.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set


@dataclass(frozen=True)
class ClubEntry:
    code: str  # short internal code, e.g. "LEI" for Leicester Tigers
    name: str  # real display name (matches the dataset's own preferred spelling)
    league: str  # "premiership" | "top14" | "urc" | "super_rugby"
    dataset_team_id: Optional[str] = None
    dataset_team_name: Optional[str] = None  # raw rugbydata team-column spelling
    wiki_page_title: Optional[str] = None  # real current Wikipedia page title
    # Real, confirmed-live data-quality quirk (the same CLASS of issue
    # `pool_builder.py` already documents for duplicate PLAYER ids, just at
    # team granularity): a handful of these clubs' own match-log file
    # (`team/<dataset_team_id>.parquet`) uses one team_id, while most of
    # their PLAYERS' individual history rows (`player/<id>.parquet`) tag
    # the exact same real matches under a second, different team_id for
    # that same club (e.g. Bordeaux Bègles: `d0460f08` in the match log,
    # but `f7391250` on most of its players' own history rows). Left
    # `None` for every club where this was checked and not needed.
    alt_dataset_team_id: Optional[str] = None
    # Real, dated, external Elo rating coverage - Sport Eden's public rugby
    # Elo dataset (https://sporteden.com/rankings/elo/rugby/download, CC BY
    # 4.0), vendored under data/sport_eden_elo/. Set to that dataset's own
    # `team` column spelling only where a club was individually, carefully
    # verified (by elo-value plausibility and absence of a suffix like "PS"/
    # "Eagles"/"Academical"/"7s" that marks a different amateur/development
    # side sharing the same common name) - left `None`, on purpose, for every
    # club where no safe match exists (honest gap, not a guess). Confirmed
    # live: Super Rugby Pacific has ZERO coverage in this dataset (it only
    # has New Zealand's domestic NPC provinces, not the Super Rugby
    # franchises - "Crusaders"/"Hurricanes"/"Chiefs"/"Blues" rows that DO
    # exist are tagged to unrelated clubs in the USA/Japan/South Africa/
    # Canada respectively, confirmed by their `country` column - not our
    # Super Rugby teams); 4 URC clubs (Connacht, Edinburgh, Ospreys,
    # Scarlets) also have no safe match (their only name-hits are suffixed
    # development/select sides).
    sport_eden_team: Optional[str] = None


CLUB_REGISTRY: List[ClubEntry] = [
    # -- Premiership Rugby (England) - competition_id 1b875d20, 10 clubs --
    ClubEntry("BAT", "Bath Rugby", "premiership", "821a6e9b", "Bath Rugby", "Bath Rugby", sport_eden_team="Bath"),
    ClubEntry("BRI", "Bristol Bears", "premiership", "b6676fa6", "Bristol Rugby", "Bristol Bears", sport_eden_team="Bristol"),
    ClubEntry("EXE", "Exeter Chiefs", "premiership", "ef6e2395", "Exeter Chiefs", "Exeter Chiefs", sport_eden_team="Exeter Chiefs"),
    ClubEntry("GLO", "Gloucester Rugby", "premiership", "3c4f2505", "Gloucester Rugby", "Gloucester Rugby", sport_eden_team="Gloucester"),
    ClubEntry("HAR", "Harlequins", "premiership", "6a2502db", "Harlequins", "Harlequin F.C.", sport_eden_team="Harlequins"),
    ClubEntry("LEI", "Leicester Tigers", "premiership", "5081cb86", "Leicester Tigers", "Leicester Tigers", sport_eden_team="Leicester Tigers"),
    # Dataset still spells this "Newcastle Falcons"; the club's current real
    # name (sponsor rename) is "Newcastle Red Bulls" per its own Wikipedia
    # page title - kept separate (display name vs dataset spelling), same
    # pattern `union_registry.py` uses for "Usa"-style spelling drift.
    ClubEntry("NEW", "Newcastle Red Bulls", "premiership", "1e02b3c3", "Newcastle Falcons", "Newcastle Red Bulls", sport_eden_team="Falcons"),
    ClubEntry("NOR", "Northampton Saints", "premiership", "30ca1553", "Northampton Saints", "Northampton Saints", sport_eden_team="Northampton Saints"),
    ClubEntry("SAL", "Sale Sharks", "premiership", "bd69e43e", "Sale Sharks", "Sale Sharks", sport_eden_team="Sale Sharks"),
    ClubEntry("SAR", "Saracens", "premiership", "ebd7f173", "Saracens", "Saracens F.C.", sport_eden_team="Saracens"),

    # -- Top 14 (France) - competition_id d0f3c9d2, 14 clubs --
    ClubEntry("BAY", "Aviron Bayonnais", "top14", "0a881579", "Bayonne", "Aviron Bayonnais", sport_eden_team="Aviron Bayonnais"),
    ClubEntry("UBB", "Bordeaux Begles", "top14", "d0460f08", "Bordeaux Begles", "Union Bordeaux Bègles", "f7391250", sport_eden_team="Bordeaux Begles"),
    ClubEntry("CAS", "Castres Olympique", "top14", "224528c2", "Castres Olympique", "Castres Olympique", "9d5622fd", sport_eden_team="Castres Olympique"),
    ClubEntry("CLE", "ASM Clermont Auvergne", "top14", "919bd8f3", "Clermont Auvergne", "ASM Clermont Auvergne", "85e672c5", sport_eden_team="Clermont"),
    ClubEntry("ROC", "Stade Rochelais", "top14", "a7183edf", "La Rochelle", "Stade Rochelais", sport_eden_team="Stade Rochelais"),
    ClubEntry("LYO", "Lyon OU", "top14", "dfd6513f", "Lyon", "Lyon OU", sport_eden_team="Lyon"),
    ClubEntry("MON", "Montpellier Herault Rugby", "top14", "b5a371a4", "Montpellier Herault", "Montpellier Hérault Rugby", "2fb1e472", sport_eden_team="Montpellier"),
    ClubEntry("PAU", "Section Paloise", "top14", "34bd3e4e", "Pau", "Section Paloise", sport_eden_team="Section Paloise"),
    ClubEntry("PER", "USA Perpignan", "top14", "5b8a6de9", "Perpignan", "USA Perpignan", sport_eden_team="USA Perpignan"),
    ClubEntry("RAC", "Racing 92", "top14", "adac1214", "Racing 92", "Racing 92", sport_eden_team="Racing 92"),
    ClubEntry("SFP", "Stade Francais", "top14", "530517e1", "Stade Francais Paris", "Stade Français", "1324eb9d", sport_eden_team="Stade Francais Paris"),
    ClubEntry("TLN", "RC Toulon", "top14", "94c0327a", "Toulon", "RC Toulon", sport_eden_team="RC Toulonnais"),
    ClubEntry("TLS", "Stade Toulousain", "top14", "69106d50", "Toulouse", "Stade Toulousain", sport_eden_team="Stade Toulousain"),
    ClubEntry("MTB", "US Montauban", "top14", "05746ea3", "Us Montauban", "US Montauban", sport_eden_team="Montauban"),

    # -- United Rugby Championship - competition_id ab1bbd78, 16 clubs --
    ClubEntry("BEN", "Benetton Rugby", "urc", "7509b4b0", "Benetton Treviso", "Benetton Rugby", "3cb0bc07", sport_eden_team="Benetton"),
    ClubEntry("BUL", "Bulls", "urc", "c588f47a", "Bulls", "Bulls (rugby union)", sport_eden_team="Bulls"),
    # Dataset still spells this "Cardiff Blues"; "Cardiff Rugby" is the
    # club's current real name per its own Wikipedia page title.
    ClubEntry("CDF", "Cardiff Rugby", "urc", "be4fac42", "Cardiff Blues", "Cardiff Rugby", sport_eden_team="Cardiff RFC"),
    ClubEntry("CON", "Connacht Rugby", "urc", "a2c2c408", "Connacht", "Connacht Rugby"),
    ClubEntry("DRA", "Dragons RFC", "urc", "ef00cb4f", "Dragons", "Dragons RFC", sport_eden_team="Dragons"),
    ClubEntry("EDI", "Edinburgh Rugby", "urc", "f249d554", "Edinburgh", "Edinburgh Rugby"),
    ClubEntry("GLA", "Glasgow Warriors", "urc", "85025c2e", "Glasgow Warriors", "Glasgow Warriors", sport_eden_team="Glasgow Warriors"),
    ClubEntry("LEN", "Leinster Rugby", "urc", "6c114c99", "Leinster", "Leinster Rugby", sport_eden_team="Leinster"),
    ClubEntry("LIO", "Lions", "urc", "fed72dd1", "Lions", "Lions (United Rugby Championship)", sport_eden_team="Lions"),
    ClubEntry("MUN", "Munster Rugby", "urc", "5459e034", "Munster", "Munster Rugby", sport_eden_team="Munster"),
    ClubEntry("OSP", "Ospreys", "urc", "8c6217c0", "Ospreys", "Ospreys (rugby union)"),
    ClubEntry("SCA", "Scarlets", "urc", "c618b954", "Scarlets", "Scarlets"),
    ClubEntry("SHA", "Sharks", "urc", "0e767076", "Sharks", "Sharks (rugby union)", sport_eden_team="Sharks"),
    ClubEntry("STO", "Stormers", "urc", "71db72fb", "Stormers", "Stormers", sport_eden_team="Stormers"),
    ClubEntry("ULS", "Ulster Rugby", "urc", "3d9ed566", "Ulster", "Ulster Rugby", sport_eden_team="Ulster"),
    ClubEntry("ZEB", "Zebre Parma", "urc", "9f5e9a0c", "Zebre", "Zebre Parma", sport_eden_team="Zebre"),

    # -- Super Rugby Pacific - competition_id cacc1678, 11 clubs --
    ClubEntry("BRU", "ACT Brumbies", "super_rugby", "25e057f2", "Brumbies", "ACT Brumbies"),
    ClubEntry("FOR", "Western Force", "super_rugby", "a525ab01", "Western Force", "Western Force"),
    ClubEntry("RED", "Queensland Reds", "super_rugby", "7d1506e2", "Queensland Reds", "Queensland Reds"),
    ClubEntry("WAR", "New South Wales Waratahs", "super_rugby", "cc84cf10", "New South Wales Waratahs", "New South Wales Waratahs"),
    ClubEntry("DRU", "Fijian Drua", "super_rugby", "2f057227", "Fijian Drua", "Fijian Drua"),
    ClubEntry("BLU", "Blues", "super_rugby", "fdae13ce", "Blues", "Blues (Super Rugby)"),
    ClubEntry("CHI", "Chiefs", "super_rugby", "d58f01a6", "Chiefs", "Chiefs (Super Rugby)"),
    ClubEntry("CRU", "Crusaders", "super_rugby", "3ee8bf6e", "Crusaders", "Crusaders (rugby union)"),
    ClubEntry("HIG", "Highlanders", "super_rugby", "3c1ddd90", "Highlanders", "Highlanders (rugby union)"),
    ClubEntry("HUR", "Hurricanes", "super_rugby", "31c501eb", "Hurricanes", "Hurricanes (rugby union)"),
    # Moana Pasifika: real team_id/fixtures exist in rugbydata, but its own
    # Wikipedia page has no maintained "Current squad" block (confirmed live
    # by `uncapped_pool.py` - see that module's own docstring) - so its
    # Wikipedia-fallback path will just return [] for the squad-merge step,
    # same honest "real club, thin extra coverage" situation as every other
    # club whose rugbydata stats carry the pool, not its Wikipedia page.
    ClubEntry("MOA", "Moana Pasifika", "super_rugby", "9009af65", "Moana Pasifika", "Moana Pasifika"),
]


# League key -> real discovered competition_id(s). Confirmed stable across
# 2023-2026 seasons (same single id every year for each of these 4 leagues -
# unlike some international competitions, no format change needed a second id).
LEAGUE_COMPETITION_IDS: Dict[str, List[str]] = {
    "premiership": ["1b875d20"],
    "top14": ["d0f3c9d2"],
    "urc": ["ab1bbd78"],
    "super_rugby": ["cacc1678"],
    # European cross-league cups (confirmed live the same way the 4 domestic
    # leagues were: grouping `fetch_season_fixture_index`'s real rows by
    # `competition_id` and checking which group's real team_ids span MULTIPLE
    # domestic leagues' own clubs - `38d2154f` had 29 real teams across
    # Premiership/Top14/URC, matching the real 2025-26 Champions Cup field
    # size; `deb277b2` had 27 across the same 3 leagues, matching the real
    # Challenge Cup field). A handful of real participants in both cups
    # (Black Lion, Cheetahs, Lions, Vannes, US Montauban - clubs outside this
    # project's 4-league scope) have no `ClubEntry`, so fixtures involving
    # them are honestly dropped by `load_real_club_fixtures`'s existing
    # "both sides must be a known club" filter, same as any other gap in
    # this project's real-data coverage - never invented or guessed around.
    "champions_cup": ["38d2154f"],
    "challenge_cup": ["deb277b2"],
}

# Each league's real season window, as 2-digit month strings - confirmed live
# against several real seasons' actual fixture dates in the dataset (not
# assumed from general knowledge). Premiership/Top14/URC all run September
# through June; Super Rugby Pacific runs February through June only; the two
# European cups run December through May (pool stage in December/January,
# knockouts in March-May - confirmed live across the 2023/2024/2025 seasons).
LEAGUE_SEASON_MONTHS: Dict[str, Set[str]] = {
    "premiership": {"09", "10", "11", "12", "01", "02", "03", "04", "05", "06"},
    "top14": {"08", "09", "10", "11", "12", "01", "02", "03", "04", "05", "06"},
    "urc": {"09", "10", "11", "12", "01", "02", "03", "04", "05", "06"},
    "super_rugby": {"02", "03", "04", "05", "06"},
    "champions_cup": {"12", "01", "02", "03", "04", "05"},
    "challenge_cup": {"12", "01", "02", "03", "04", "05"},
}

LEAGUE_DISPLAY_NAMES: Dict[str, str] = {
    "premiership": "Premiership Rugby",
    "top14": "Top 14",
    "urc": "United Rugby Championship",
    "super_rugby": "Super Rugby Pacific",
    "champions_cup": "European Rugby Champions Cup",
    "challenge_cup": "EPCR Challenge Cup",
}

# Competitions that span MULTIPLE domestic leagues' clubs at once (as opposed
# to one league's own clubs playing only each other) - callers that need
# "every real club that could show up in this competition" (season-mode
# squad lookups, the Tournament-mode team-name -> code map) must search the
# WHOLE registry for these, not just `CLUBS_BY_LEAGUE[key]` (which only ever
# holds clubs whose OWN domestic league is literally this key).
EUROPEAN_CUP_KEYS: List[str] = ["champions_cup", "challenge_cup"]

CLUBS_BY_CODE: Dict[str, ClubEntry] = {c.code: c for c in CLUB_REGISTRY}
CLUBS_BY_LEAGUE: Dict[str, List[ClubEntry]] = {}
for _c in CLUB_REGISTRY:
    CLUBS_BY_LEAGUE.setdefault(_c.league, []).append(_c)
