#!/usr/bin/env python
"""Downloads the data behind the current squads again. The game keeps whatever
it has downloaded once, so without this a new cap or a transfer never shows up.

For each team that is its match log, the match logs of everybody in its squads
of the season, and its Wikipedia page. Old tournaments, legends and logos
don't change and are left alone. What can't be reached keeps its old copy.

    python scripts/refresh_cache.py --teams ENG,FRA,BAT
    python scripts/refresh_cache.py --teams ENG --season 2025
    python scripts/refresh_cache.py --all

Restart the game afterwards. It then works the squads out again, which takes a
few minutes in the background.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rugby_sim.data.sources import rugby_data_client as dataset
from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.data.sources.kept_on_disk import forget_everything
from rugby_sim.data.sources.match_history import players_in_season
from rugby_sim.data.sources.pool_builder import DEFAULT_SEASON
from rugby_sim.data.sources.union_registry import ALL_TEAM_IDS, UNION_REGISTRY
from rugby_sim.data.sources.wikipedia_squad import fetch_wikitext

_UNION_PAGES = {union.code: union.wiki_page_title for union in UNION_REGISTRY}


def _sources(code: str) -> Tuple[List[str], Optional[str]]:
    """The team's ids in the dataset and the title of its Wikipedia page."""
    if code in ALL_TEAM_IDS:
        ids, page = [ALL_TEAM_IDS[code][0]], _UNION_PAGES.get(code)
    else:
        club = CLUBS_BY_CODE[code]
        ids, page = [club.dataset_team_id, club.alt_dataset_team_id], club.wiki_page_title
    return [team_id for team_id in ids if team_id], page


def refresh(codes: Iterable[str], season: str) -> List[str]:
    """Returns what could not be reached."""
    sources = [_sources(code) for code in codes]
    team_ids = [team_id for ids, _page in sources for team_id in ids]
    with ThreadPoolExecutor(8) as threads:
        def download(files: List[str]) -> List[str]:
            return [file for file, done in zip(files, threads.map(dataset.refresh, files)) if not done]

        failed = download([f"team/{team_id}.parquet" for team_id in team_ids])
        dataset.fetch_team_matches.cache_clear()
        players = sorted({player for team_id in team_ids for player in players_in_season(team_id, season)})
        failed += download(["player/player_registry.parquet"] + [f"player/{player}.parquet" for player in players])
    failed += [page for _ids, page in sources if page and fetch_wikitext(page, use_cache=False) is None]
    forget_everything()
    return failed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--teams", "--unions", default="", help="codes of unions and clubs, e.g. ENG,FRA,BAT")
    parser.add_argument("--all", action="store_true", help="every union and every club")
    parser.add_argument("--season", default=DEFAULT_SEASON, help=f"default: {DEFAULT_SEASON}")
    args = parser.parse_args()

    known = [*ALL_TEAM_IDS, *CLUBS_BY_CODE]
    codes = known if args.all else [code.strip().upper() for code in args.teams.split(",") if code.strip()]
    if not codes:
        parser.error("pass --teams CODE1,CODE2 or --all")
    unknown = [code for code in codes if code not in known]
    if unknown:
        parser.error(f"unknown team code: {', '.join(unknown)}")

    print(f"Downloading the data of {len(codes)} team(s) for season {args.season}...")
    failed = refresh(codes, args.season)
    if failed:
        print(f"Not reached, the old copy stays: {', '.join(failed)}")
    print("Done. Restart the game to see the new squads.")


if __name__ == "__main__":
    main()
