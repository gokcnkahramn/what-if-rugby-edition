"""The clubs: their names, leagues and seasons, and how each source calls them.

All ids come from the match log of rugbydata itself (`fetch_season_fixture_index`, grouped by
competition), and so do the seasons: a club belongs to a league in the years it played there.

- Clubs that are gone stay in the list, because past seasons are played as well: Wasps, Worcester
  and London Irish after 2022-23, the Melbourne Rebels after 2024.
- A club that was in two leagues has an entry in each of them, with two codes and one team id:
  Brive, Oyonnax, Vannes and Montauban.
- A club with a new name has one entry if the log kept its id (Newcastle Falcons), otherwise two
  (Green Rockets Tokatsu, then Urayasu D-Rocks). Griffons and Kavaliers followed each other in the
  same place of the Currie Cup.
- Blue Bulls, Golden Lions, Sharks XV and Western Province are the second teams of clubs in the
  United Rugby Championship, with ids of their own.

What is known about the leagues is in `club_registry.py`, which is also the module to ask.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class ClubEntry:
    code: str  # "LEI"
    name: str  # as the game shows it
    league: str  # a key of `LEAGUE_DISPLAY_NAMES`
    dataset_team_id: Optional[str] = None
    dataset_team_name: Optional[str] = None  # as the match log spells it
    wiki_page_title: Optional[str] = None
    # Some clubs have a second id in the log, on most rows of their players
    # (`player/<id>.parquet`): Bordeaux Begles are `d0460f08` and `f7391250`.
    alt_dataset_team_id: Optional[str] = None
    # The club in the Elo ratings of Sport Eden (`data/sport_eden_elo/`, CC BY 4.0). Only if it is
    # surely the same one, many names there belong to second teams or to clubs of other countries.
    # None of Super Rugby is in them, nor are Connacht, Edinburgh, Ospreys and Scarlets.
    sport_eden_team: Optional[str] = None
    # The years in which its seasons begin, both included. None: since before 2022, or until today.
    first_season: Optional[str] = None
    last_season: Optional[str] = None
    # Years in between without it. Vannes went down for one season and came back.
    excluded_seasons: tuple = ()
    # The club this one is the second team of. They share their players.
    first_team: Optional[str] = None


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

    # -- Premiership: real, now-defunct clubs --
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
    # within this project's 2022+ scope --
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

    # -- Super Rugby Pacific: real, now-axed club --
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
    ClubEntry("BIA", "Biarritz Olympique", "pro_d2", "6cd4b046", "Biarritz Olympique", "Biarritz Olympique Pays Basque",
              alt_dataset_team_id="d04bd1b8"),

    # -- Pro D2 (France, 2nd tier) - competition_id 91f4b76e, real coverage
    # confirmed live only for seasons 2024/2025 --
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
    # Stade Niçois, called Nissa Rugby since July 2025. Its page is about the
    # team of today, one league below, so it can't help with the squad of
    # 2024-25 (`wiki_page_title=None`); the real rugbydata stats carry it.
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
    ClubEntry("MTP", "US Montauban", "pro_d2", "05746ea3", "Us Montauban", "US Montauban", excluded_seasons=("2025",)),

    # -- Currie Cup (South Africa) - competition_id 62772efd, real coverage
    # confirmed live for seasons 2023/2024/2025 --
    # 4 of these 8 are second/development sides of a URC-integrated union,
    # confirmed as genuinely distinct dataset team_ids from their URC
    # sibling (own code, own roster, never shared) - see module docstring.
    ClubEntry("VBU", "Blue Bulls", "currie_cup", "97df87d6", "Blue Bulls", "Blue Bulls", first_team="BUL"),
    ClubEntry("GLI", "Golden Lions", "currie_cup", "83a6ab83", "Golden Lions", "Golden Lions Rugby Union", first_team="LNS"),
    ClubEntry("GRQ", "Griquas", "currie_cup", "1aada6ac", "Griquas", "Griquas (rugby union)"),
    ClubEntry("PUM", "Pumas", "currie_cup", "54a398dc", "Pumas", "Pumas (Currie Cup)"),
    ClubEntry("SHX", "Sharks XV", "currie_cup", "62fcb2d0", "Sharks Xv", "Sharks (rugby union)", first_team="SHA"),
    ClubEntry("WPR", "Western Province", "currie_cup", "431b2c76", "Western Province", "Western Province (rugby union)", first_team="STO"),
    # Two different unions: the Griffons played here until 2024, the
    # Kavaliers (Boland) qualified for 2025.
    ClubEntry("GRF", "Griffons", "currie_cup", "146f85fa", "Griffons", "Griffons (rugby union)", last_season="2024"),
    # "Boland Cavaliers" on Wikipedia. Only its crest comes from there
    # (`club_logos.py`), the squad from the real rugbydata stats alone.
    ClubEntry("KAV", "Kavaliers", "currie_cup", "f391b1d8", "Kavaliers", None, first_season="2025"),

    # -- Japan Rugby League One - competition_id 5aa5983c, real coverage
    # confirmed live for seasons 2023/2024/2025 --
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
    # team_ids - 2 separate entries, not 1 merged.
    ClubEntry("URD", "Urayasu D-Rocks", "japan_league_one", "853d7117", "Urayasu D Rocks", "Urayasu D-Rocks", first_season="2024"),
    ClubEntry("GRT", "Green Rockets Tokatsu", "japan_league_one", "dd492cdf", "Green Rockets Tokatsu", "Green Rockets Tokatsu", last_season="2023"),
]
