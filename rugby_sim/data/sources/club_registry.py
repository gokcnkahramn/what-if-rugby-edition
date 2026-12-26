"""Single source of truth for domestic club configuration - dataset
team_id/raw team-name, display name, league, and Wikipedia squad page title -
same convention as `union_registry.py` (read that module's own docstring for
the rationale: one registry instead of scattering this across several dicts).

Scope (per the approved "club rugby" plan): the 4 leagues this project
already touches for the uncapped-player pool (`uncapped_pool.py`) -
Premiership Rugby, Top 14, United Rugby Championship, Super Rugby Pacific -
plus 3 later additions (see "Pro D2 and Currie Cup" and "Japan Rugby
League One" sections below): Pro D2 (France, 2nd tier), Currie Cup (South
Africa), and Japan Rugby League One. No other league, and no European
cross-league competition (Champions Cup/Challenge Cup), is in scope.

## Japan Rugby League One (added later, full league)

Real `competition_id` `5aa5983c`, confirmed live via
`fetch_season_fixture_index` to have genuine fixture-level and player-level
box-score data for the 2023/2024/2025 seasons (comparable in completeness
to an existing Tier-2 league like Top 14, confirmed by direct player-
history sampling). 2024 (92 fixtures, 13 teams) is the most stable full
season and is the primary season used; the real month window is
December-June (`{"12","01","02","03","04","05","06"}`), NOT the Sept-June
window every other tracked league here uses.

Roster churn across the 3 confirmed seasons (all real, not guessed):
Hanazono Kintetsu Liners (present 2023/2024) was relegated out after the
2024 season - `last_season="2024"`. "Green Rockets Tokatsu" (2023) and
"Urayasu D-Rocks" (2024+) are the SAME real club after a sponsor/brand
rename, but the dataset tracks them under two genuinely different
`dataset_team_id`s (`dd492cdf` vs `853d7117`) - same convention as Currie
Cup's Griffons/Kavaliers above: two separate `ClubEntry` rows with
`last_season="2023"`/`first_season="2024"` respectively, not one merged
entry. The other 11 teams are stable across all 3 seasons.

## Pro D2 and Currie Cup (added later, full leagues)

Both already had a single scaffolding club each (Biarritz Olympique/
Cheetahs) added earlier only to support their Challenge Cup participation -
`pro_d2`'s/`currie_cup`'s own `competition_id`s (`91f4b76e`/`62772efd`) were
therefore already known. Confirmed live via `fetch_season_fixture_index`
across the 2023-2025 seasons: Pro D2 has NO real fixture data in this
dataset before season "2024" (2023 and earlier return zero rows for
`91f4b76e`) - "2024" (16 teams) and "2025" (18 teams, the larger roster
reflecting mid-season promotion/relegation churn) are the only two real,
usable seasons. Currie Cup has real data back to "2023" (8 teams each
season, confirmed stable).

Real month-range check (the ONLY way this was actually confirmed, not
assumed from the already-tracked French/South African leagues' own
windows): Pro D2 fixtures really do span the same Aug-June window Top 14
already uses (no change needed there). Currie Cup's real fixture dates
across all 3 confirmed seasons cluster in March-September - the OLD
`LEAGUE_SEASON_MONTHS["currie_cup"]` entry (a Sept-June copy-paste from the
European leagues, added when Currie Cup was only a single-club stat-sample
bucket and this window was never actually exercised) was wrong and has been
corrected below now that a real Currie Cup season needs to be generated.

**Currie Cup squad-overlap handling**: 4 of the 8 real Currie Cup teams are
second/development sides of a South African union ALREADY in the URC under
a different brand - confirmed as genuinely distinct `team_id`s in the
dataset (not duplicate references to the URC parent), so each gets its own
separate `ClubEntry` with its own real identity and its own real roster,
never sharing a `dataset_team_id` with its URC sibling: Blue Bulls (vs
URC's "Bulls"), Golden Lions (vs URC's "Lions"), Sharks XV (vs URC's
"Sharks"), Western Province (vs URC's "Stormers"). The other 4 Currie Cup
teams (Cheetahs, Griquas, Pumas, and Griffons/Kavaliers depending on
season) have no URC-affiliated sibling at all.

Griffons (`146f85fa`) and Kavaliers (`f391b1d8`) occupy the SAME Currie Cup
slot in different seasons, not two simultaneous teams - confirmed live:
Griffons present 2023/2024, replaced by Kavaliers from 2025 onward (a real
rebrand/restructure, not a guess) - `last_season="2024"`/`first_season=
"2025"` reflect that.

Pro D2's own 3 "yo-yo" clubs that also already have a Top 14 `ClubEntry`
(Oyonnax, Brive, Vannes, Us Montauban - see "Historical clubs" above) get a
SECOND `ClubEntry` each, under `league="pro_d2"`, with a different `code`
(their Top 14 code is already taken) but the SAME real `dataset_team_id`/
`wiki_page_title` as their existing Top 14 entry (same real club, just
tracked once per league it was actually in that season) - season bounds
set as the real confirmed complement of their Top 14 span, not guessed:
Oyonnax (Top 14 only in 2023) excludes 2023 from its Pro D2 span; Brive
(Top 14 through 2022) starts its Pro D2 span at 2023; Vannes (Top 14 2024+,
confirmed OUT only in 2025) gets a Pro D2 span of exactly 2025; Us
Montauban (Top 14 only in 2025, confirmed present in Pro D2's own "2024"
season bucket) gets a Pro D2 span ending at 2024, matching its Top 14
entry's exclusivity for 2025 rather than double-registering that season.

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

## Historical clubs (real, no-longer-current, within the 2022+ scope)

This project replays real PAST seasons (Tournament/Season mode), so a
"current clubs only" registry silently drops every real match a since-
relegated/collapsed club played - confirmed live as a real bug: e.g.
Wikipedia's "2022-23 Premiership Rugby" article genuinely lists London
Irish/Wasps RFC/Worcester Warriors alongside today's 10 clubs, but this
registry (pre-fix) only recognised the current 10, so `club_fixtures_wiki.
_resolve_team` silently dropped every fixture naming one of those 3 -
not just THEIR matches, but it also meant the season's remaining clubs'
own match counts came out short (they really did play those 3 clubs
before they collapsed).

`ClubEntry.first_season`/`last_season` (added below) fix this: a season-
start-year string (same convention as `load_real_club_fixtures`'s own
`season` parameter), inclusive, `None` meaning "not bounded on this side"
(still-open for a currently-active club's `last_season`; unresearched for
a historical club's `first_season` - this project's scope starts at 2022,
so no club's `first_season` needed confirming further back than that).
Every span below was confirmed live against `fetch_season_fixture_index`
per real season (not guessed): a club's own name/team_id only appears in
the seasons listed.

- Premiership: **Wasps RFC** (`117c9911`), **Worcester Warriors**
  (`b150e716`), **London Irish** (`83533902`) - all three real, now-defunct
  clubs, confirmed present in the real 2021-22 AND 2022-23 seasons, absent
  from 2023-24 onward (all three went into administration/were expelled
  during 2022-23) - `last_season="2022"`.
- Top 14: **Brive** (`d416d837`) confirmed in 2021-22 and 2022-23, relegated
  before 2023-24 - `last_season="2022"`. **Oyonnax** (`f16ac41b`) confirmed
  ONLY in 2023-24 (promoted in, relegated back out the same season) -
  `first_season=last_season="2023"`. **Vannes** (`2fd4e8bc`) confirmed
  ONLY in 2024-25 (promoted in, relegated back out) - `first_season=
  last_season="2024"` (this supersedes the old, more conservative "just
  leave it out" note that used to live here).
- Super Rugby Pacific: **Melbourne Rebels** (`9d80e635`) confirmed present
  2022-23 through 2024, absent from 2025 onward (the club was placed into
  administration and axed from the competition after the 2024 season) -
  `last_season="2024"`.

(Biarritz Olympique - confirmed present only in the real 2021-22 season,
entirely before this project's 2022+ scope - is deliberately left
unregistered; it would need no further Top 14 fixture anyway.)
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
    # Season-start-year strings (same convention as `load_real_club_fixtures`'s
    # `season` param), inclusive on both ends - see the module docstring's
    # "Historical clubs" section. `None` on `first_season` means "not bounded
    # this far back" (true for every currently-active club, since this
    # project's scope starts at 2022); `None` on `last_season` means "still
    # active today" - the default for every club below unless overridden.
    first_season: Optional[str] = None
    last_season: Optional[str] = None
    # Single real one-season (or more) GAPS inside an otherwise-continuous
    # span - e.g. Vannes: in Top 14 2024, out for 2025 (Montauban's one
    # promoted season), back in for 2026 - a plain first/last range alone
    # can't express that "back in" without also re-admitting the 2025 gap.
    # Confirmed live per-season from real fixture data, same as every other
    # span on this page - never guessed.
    excluded_seasons: tuple = ()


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

    # -- Premiership: real, now-defunct clubs (see module docstring) --
    ClubEntry("WAS", "Wasps RFC", "premiership", "117c9911", "Wasps", "Wasps RFC", last_season="2022"),
    ClubEntry("WOR", "Worcester Warriors", "premiership", "b150e716", "Worcester Warriors", "Worcester Warriors", last_season="2022"),
    ClubEntry("LIR", "London Irish", "premiership", "83533902", "London Irish", "London Irish", last_season="2022"),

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
    # Promoted into Top 14 for the real 2025-26 season (confirmed absent
    # from the real 2022-23/2023-24/2024-25 seasons' own fixture data) -
    # `first_season="2025"` so a historical-season query doesn't wrongly
    # treat Montauban as already in the league before it really was.
    # Confirmed live against the real `transientlunatic/Rugby-Data` repo's
    # own 2026-27 Top 14 fixture list: Montauban is ABSENT from it (Vannes
    # is back instead) - a real one-season-only promotion/relegation
    # (confirmed in 2025-26, confirmed out by 2026-27), not an open-ended
    # "still there" - `last_season="2025"` reflects that.
    ClubEntry("MTB", "US Montauban", "top14", "05746ea3", "Us Montauban", "US Montauban", sport_eden_team="Montauban", first_season="2025", last_season="2025"),

    # -- Top 14: real clubs that were relegated/only briefly promoted
    # within this project's 2022+ scope (see module docstring) --
    ClubEntry("BRV", "Brive", "top14", "d416d837", "Brive", "CA Brive", last_season="2022"),
    ClubEntry("OYO", "Oyonnax", "top14", "f16ac41b", "Oyonnax", "Oyonnax Rugby", first_season="2023", last_season="2023"),
    # Relegated after the real 2024-25 season (`last_season="2024"` below
    # used to be correct for that), but confirmed live back in Top 14 for
    # the real, currently in-progress 2026-27 season (per the same
    # Rugby-Data repo check above) - `last_season=None` (open-ended)
    # reflects that it's active again as of the latest real data checked,
    # with 2025 itself (the one Montauban season) as the only real gap.
    ClubEntry("VAN", "Vannes", "top14", "2fd4e8bc", "Vannes", "RC Vannes", first_season="2024", last_season=None, excluded_seasons=("2025",)),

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
    # Code "LNS" (not the more obvious "LIO") - "LIO" is already the British
    # & Irish Lions invitational union's own code (`data/national_teams/lions.py`),
    # and a shared code made this club's crest/colors/pattern silently win
    # over the real Lions' in every merged lookup (`/api/logos`'s `available`/
    # `colors`/`patterns` dicts only have one slot per code) - user-reported,
    # with the SAME collision also found for Chile/Chiefs ("CHI", see below).
    ClubEntry("LNS", "Lions", "urc", "fed72dd1", "Lions", "Lions (United Rugby Championship)", sport_eden_team="Lions"),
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
    # Code "CHF" (not "CHI") - "CHI" is Chile's own union code, and the
    # shared code made this club's crest silently win over Chile's in
    # `/api/logos`'s merged lookup (user-reported: Chile's crest showed the
    # Chiefs' badge instead) - see "LNS" above for the same fix applied to
    # the Lions/British & Irish Lions collision.
    ClubEntry("CHF", "Chiefs", "super_rugby", "d58f01a6", "Chiefs", "Chiefs (Super Rugby)"),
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

    # -- Super Rugby Pacific: real, now-axed club (see module docstring) --
    ClubEntry("REB", "Melbourne Rebels", "super_rugby", "9d80e635", "Melbourne Rebels", "Melbourne Rebels", last_season="2024"),

    # -- Cheetahs' and Biarritz's own full leagues (Currie Cup/Pro D2) are
    # defined further below, now that both are tracked as full leagues, not
    # single-club buckets - these 2 entries stay here unchanged (nothing
    # about their own registration needed to change).
    ClubEntry("CHE", "Cheetahs", "currie_cup", "578241c8", "Cheetahs", "Cheetahs (rugby union)"),
    # -- Georgian Rugby: still a single-club bucket (Georgia's own domestic
    # league isn't tracked by this project) - Black Lion's real domestic
    # competition is NONE of the leagues above, so it keeps its own bucket.
    ClubEntry("BLL", "Black Lion", "georgia_rugby", "5180682b", "Black Lion", "Black Lion (rugby union)"),
    ClubEntry("BIA", "Biarritz Olympique", "pro_d2", "6cd4b046", "Biarritz Olympique", "Biarritz Olympique Pays Basque"),

    # -- Pro D2 (France, 2nd tier) - competition_id 91f4b76e, real coverage
    # confirmed live only for seasons 2024/2025 (see module docstring) --
    ClubEntry("AGN", "SU Agen", "pro_d2", "19caba7a", "Agen", "SU Agen"),
    ClubEntry("AUR", "Stade Aurillacois", "pro_d2", "8b3463f1", "Aurillac", "Stade Aurillacois"),
    ClubEntry("BEZ", "AS Beziers Herault", "pro_d2", "893fa1ce", "Beziers", "AS Beziers Herault"),
    # Confirmed absent from the real 2024 Pro D2 season, present from 2025
    # (promoted in) - `first_season="2025"`.
    ClubEntry("CAR", "US Carcassonne", "pro_d2", "44ca4302", "Carcassonne", "US Carcassonne", first_season="2025"),
    ClubEntry("COL", "Colomiers Rugby", "pro_d2", "1e5397f3", "Colomiers", "Colomiers Rugby"),
    ClubEntry("DAX", "US Dax", "pro_d2", "872c8a5f", "Dax", "US Dax"),
    ClubEntry("GRE", "FC Grenoble", "pro_d2", "a52b46a5", "Grenoble", "FC Grenoble"),
    ClubEntry("MDM", "Stade Montois", "pro_d2", "b5c8e8c1", "Mont De Marsan", "Stade Montois"),
    # No usable Wikipedia page found live (the obvious "RC Nice" title is a
    # DIFFERENT, defunct 2012 club, not today's real Pro D2 side; several
    # other real-name guesses for the current club all failed to resolve) -
    # left `wiki_page_title=None`, an honest gap, same convention as Moana
    # Pasifika - the real rugbydata stats still carry this club's pool.
    # Confirmed live: a full real 2024-25 Pro D2 season (29 fixtures, home
    # and away legs against every other club), but essentially absent from
    # the real 2025-26 season (only one stray Aug-2026 fixture recorded,
    # consistent with relegation after 2024-25, not an in-progress gap) -
    # `last_season="2024"`.
    ClubEntry("NIC", "Nice", "pro_d2", "6292f070", "Nice", None, last_season="2024"),
    ClubEntry("PRV", "Provence Rugby", "pro_d2", "ae6fad95", "Provence Rugby", "Provence Rugby"),
    ClubEntry("SOY", "Soyaux Angouleme XV Charente", "pro_d2", "d5822444", "Soyaux Angouleme", "Soyaux Angoulême XV Charente"),
    ClubEntry("NEV", "USON Nevers", "pro_d2", "acc26931", "Uso Nevers", "USON Nevers"),
    ClubEntry("VAR", "Valence Romans Drome Rugby", "pro_d2", "e9266711", "Valence Romans", "Valence Romans Drôme Rugby"),

    # -- Pro D2: the 2nd `ClubEntry` for each Top-14/Pro-D2 "yo-yo" club -
    # same real club/dataset_team_id/wiki_page_title as its Top 14 entry
    # above, a different `code` (its Top 14 code is already taken), season
    # bounds confirmed live as the real complement of its Top 14 span (see
    # module docstring's "Pro D2 and Currie Cup" section) --
    ClubEntry("OYP", "Oyonnax", "pro_d2", "f16ac41b", "Oyonnax", "Oyonnax Rugby", excluded_seasons=("2023",)),
    ClubEntry("BRP", "Brive", "pro_d2", "d416d837", "Brive", "CA Brive", first_season="2023"),
    ClubEntry("VNP", "Vannes", "pro_d2", "2fd4e8bc", "Vannes", "RC Vannes", first_season="2025", last_season="2025"),
    ClubEntry("MTP", "US Montauban", "pro_d2", "05746ea3", "Us Montauban", "US Montauban", last_season="2024"),

    # -- Currie Cup (South Africa) - competition_id 62772efd, real coverage
    # confirmed live for seasons 2023/2024/2025 (see module docstring) --
    # 4 of these 8 are second/development sides of a URC-integrated union,
    # confirmed as genuinely distinct dataset team_ids from their URC
    # sibling (own code, own roster, never shared) - see module docstring.
    ClubEntry("VBU", "Blue Bulls", "currie_cup", "97df87d6", "Blue Bulls", "Blue Bulls"),
    ClubEntry("GLI", "Golden Lions", "currie_cup", "83a6ab83", "Golden Lions", "Golden Lions Rugby Union"),
    ClubEntry("GRQ", "Griquas", "currie_cup", "1aada6ac", "Griquas", "Griquas (rugby union)"),
    ClubEntry("PUM", "Pumas", "currie_cup", "54a398dc", "Pumas", "Pumas (Currie Cup)"),
    ClubEntry("SHX", "Sharks XV", "currie_cup", "62fcb2d0", "Sharks Xv", "Sharks (rugby union)"),
    ClubEntry("WPR", "Western Province", "currie_cup", "431b2c76", "Western Province", "Western Province (rugby union)"),
    # Griffons/Kavaliers occupy the same real Currie Cup slot in different
    # seasons (a real rebrand/restructure, confirmed live, not two
    # simultaneous teams) - see module docstring.
    ClubEntry("GRF", "Griffons", "currie_cup", "146f85fa", "Griffons", "Griffons (rugby union)", last_season="2024"),
    # No usable Wikipedia page found live for "Kavaliers" specifically (the
    # one plausible predecessor-brand guess, "SWD Eagles", doesn't even
    # mention the name) - left `wiki_page_title=None`, honest gap.
    ClubEntry("KAV", "Kavaliers", "currie_cup", "f391b1d8", "Kavaliers", None, first_season="2025"),

    # -- Japan Rugby League One - competition_id 5aa5983c, real coverage
    # confirmed live for seasons 2023/2024/2025 (see module docstring) --
    ClubEntry("BRT", "Black Rams Tokyo", "japan_league_one", "4ec76284", "Blackrams Tokyo", "Black Rams Tokyo"),
    ClubEntry("HKL", "Hanazono Kintetsu Liners", "japan_league_one", "f1274186", "Hanazono Kintetsu Liners", "Hanazono Kintetsu Liners", last_season="2024"),
    ClubEntry("KKS", "Kobelco Kobe Steelers", "japan_league_one", "e9c9c61d", "Kobelco Kobe Steelers", "Kobelco Kobe Steelers"),
    ClubEntry("KUB", "Kubota Spears", "japan_league_one", "191fadb7", "Kubota Spears", "Kubota Spears"),
    ClubEntry("MHH", "Mie Honda Heat", "japan_league_one", "ad805c09", "Mie Honda Heat", "Mie Honda Heat"),
    ClubEntry("MSD", "Mitsubishi Sagamihara Dynaboars", "japan_league_one", "e18eccaa", "Mitsubishi Sagamihara Dynaboars", "Mitsubishi Sagamihara DynaBoars"),
    ClubEntry("SWK", "Saitama Wild Knights", "japan_league_one", "29dd316b", "Saitama Wild Knights", "Saitama Wild Knights"),
    ClubEntry("SBR", "Shizuoka Blue Revs", "japan_league_one", "b523256e", "Shizuoka Bluerevs", "Shizuoka Blue Revs"),
    ClubEntry("TSG", "Tokyo Sungoliath", "japan_league_one", "4148a077", "Tokyo Sungoliath", "Tokyo Sungoliath"),
    ClubEntry("TBL", "Toshiba Brave Lupus Tokyo", "japan_league_one", "76441199", "Toshiba Brave Lupus Tokyo", "Toshiba Brave Lupus Tokyo"),
    ClubEntry("TYV", "Toyota Verblitz", "japan_league_one", "94b19a71", "Toyota Verblitz", "Toyota Verblitz"),
    ClubEntry("YCE", "Yokohama Canon Eagles", "japan_league_one", "a659d6d1", "Yokohama Canon Eagles", "Yokohama Canon Eagles"),
    # Urayasu D-Rocks and Green Rockets Tokatsu are the same real club
    # before/after a sponsor rename, tracked under 2 different dataset
    # team_ids (see module docstring) - 2 separate entries, not 1 merged.
    ClubEntry("URD", "Urayasu D-Rocks", "japan_league_one", "853d7117", "Urayasu D Rocks", "Urayasu D-Rocks", first_season="2024"),
    ClubEntry("GRT", "Green Rockets Tokatsu", "japan_league_one", "dd492cdf", "Green Rockets Tokatsu", "Green Rockets Tokatsu", last_season="2023"),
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
    # Challenge Cup field). Black Lion/Cheetahs/Biarritz Olympique (real
    # participants outside this project's original 4-league scope) now have
    # their own `ClubEntry` below, each with its own real competition_id for
    # its own domestic competition (confirmed live by grouping their own
    # match rows by `competition_id`) - Lions/Vannes/US Montauban were
    # already covered (URC/Top14 members respectively), contrary to an
    # earlier, stale version of this comment.
    "champions_cup": ["38d2154f"],
    "challenge_cup": ["deb277b2"],
    # Cheetahs' real South African domestic competition (confirmed live).
    "currie_cup": ["62772efd"],
    # Black Lion has no other real competition_id in this dataset at all
    # (its domestic Georgian league isn't tracked here) - its own Challenge
    # Cup appearances are the only real stats available for it, so they're
    # deliberately included here too (used only for this club's OWN squad-
    # building pass, not for any fixture recovery).
    "georgia_rugby": ["deb277b2"],
    # Biarritz Olympique: real Pro D2 id, plus its real 2022 Top 14 id (a
    # since-relegated stint, still real rugbydata rows) and its own
    # Challenge Cup appearances, all included for a broader real stat
    # sample (same rationale as Black Lion above).
    "pro_d2": ["91f4b76e", "d0f3c9d2", "deb277b2"],
    # Japan Rugby League One's own real competition_id (confirmed live).
    "japan_league_one": ["5aa5983c"],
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
    # Currie Cup and Pro D2 are now full leagues (see module docstring) -
    # these windows are real, confirmed live against actual fixture dates
    # across the 2023-2025 seasons, not copy-pasted placeholders. Currie
    # Cup's real window (March-September) is notably NOT the Sept-June
    # window every European league here uses - an earlier placeholder entry
    # wrongly assumed it was, but that was never exercised until Currie Cup
    # became a full league. Pro D2's real window does match Top 14's own
    # Aug-June window, confirmed live.
    "currie_cup": {"03", "04", "05", "06", "07", "08", "09"},
    # `georgia_rugby` is still a single-club bucket (see module docstring) -
    # this entry only exists so the European-cup fixture-recovery loop
    # above (which walks every key here) includes Black Lion in its "known
    # real club" set. Its actual month window is irrelevant since
    # `load_real_club_fixtures` is never called on this key directly.
    "georgia_rugby": {"09", "10", "11", "12", "01", "02", "03", "04", "05", "06"},
    "pro_d2": {"08", "09", "10", "11", "12", "01", "02", "03", "04", "05", "06"},
    # Japan Rugby League One's real window (Dec-June) - confirmed live
    # against actual fixture dates across the 2023-2025 seasons, notably
    # NOT the Sept-June window every other tracked league here uses.
    "japan_league_one": {"12", "01", "02", "03", "04", "05", "06"},
}

LEAGUE_DISPLAY_NAMES: Dict[str, str] = {
    "premiership": "Premiership Rugby",
    "top14": "Top 14",
    "urc": "United Rugby Championship",
    "super_rugby": "Super Rugby Pacific",
    "champions_cup": "European Rugby Champions Cup",
    "challenge_cup": "EPCR Challenge Cup",
    "currie_cup": "Currie Cup",
    "georgia_rugby": "Georgian Rugby",
    "pro_d2": "Pro D2",
    "japan_league_one": "Japan Rugby League One",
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


def clubs_active_in_season(league_key: str, season: str) -> List[ClubEntry]:
    """Every club (current AND historical) that was really a member of
    `league_key` during the real season starting in `season` - the
    season-aware replacement for blindly using `CLUBS_BY_LEAGUE[league_key]`
    (which would wrongly include e.g. today's "US Montauban" for a 2024
    Top 14 query, and wrongly exclude that season's real "Vannes") - see
    the module docstring's "Historical clubs" section for why this matters."""
    season_year = int(season)
    return [
        entry for entry in CLUBS_BY_LEAGUE.get(league_key, [])
        if (entry.first_season is None or int(entry.first_season) <= season_year)
        and (entry.last_season is None or season_year <= int(entry.last_season))
        and season not in entry.excluded_seasons
    ]
