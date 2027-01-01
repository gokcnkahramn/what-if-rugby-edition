"""`scripts/refresh_cache.py` replaces our copies of a team's data."""

import io
import sys

import pandas as pd
import pytest

from rugby_sim.data.sources import kept_on_disk
from rugby_sim.data.sources import rugby_data_client as client
from scripts import refresh_cache


def _parquet(**columns) -> bytes:
    buffer = io.BytesIO()
    pd.DataFrame(columns).to_parquet(buffer)
    return buffer.getvalue()


@pytest.fixture
def online(monkeypatch, tmp_path):
    """What the dataset holds now: {file: content}. Everything else can't be
    reached. Our own copies are in a folder of their own."""
    files = {
        "team/ireland.parquet": _parquet(game_date=["20260201"], players=[["veteran", "newcomer"]]),
        "player/player_registry.parquet": b"registry",
        "player/veteran.parquet": b"41 caps",
        "player/newcomer.parquet": b"1 cap",
    }
    monkeypatch.setattr(client, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(client, "_download", lambda url: files.get(url[len(client.RAW_BASE) + 1:]))
    monkeypatch.setattr(kept_on_disk, "_FOLDER", tmp_path / "prepared")
    monkeypatch.setattr(refresh_cache, "_sources", lambda code: (["ireland"], "Ireland national rugby union team"))
    monkeypatch.setattr(refresh_cache, "fetch_wikitext", lambda page, use_cache: "current squad")
    client.fetch_team_matches.cache_clear()
    yield files
    client.fetch_team_matches.cache_clear()


def _our_copy(name: str, content: bytes) -> None:
    file = client.cached_file(name)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(content)


def test_known_players_get_their_new_matches_too(online):
    _our_copy("player/veteran.parquet", b"40 caps")
    _our_copy("prepared/squad.pickle", b"with 40 caps")
    assert refresh_cache.refresh(["IRE"], "2026") == []
    assert client.cached_file("player/veteran.parquet").read_bytes() == b"41 caps"
    assert client.cached_file("player/newcomer.parquet").read_bytes() == b"1 cap"
    assert not client.cached_file("prepared/squad.pickle").exists(), "the squads have to be worked out again"


def test_the_old_copy_stays_when_the_new_one_cannot_be_reached(online):
    _our_copy("player/veteran.parquet", b"40 caps")
    del online["player/veteran.parquet"]
    assert refresh_cache.refresh(["IRE"], "2026") == ["player/veteran.parquet"]
    assert client.cached_file("player/veteran.parquet").read_bytes() == b"40 caps"


def test_every_team_of_the_game_has_a_source():
    for code in [*refresh_cache.ALL_TEAM_IDS, *refresh_cache.CLUBS_BY_CODE]:
        team_ids, page = refresh_cache._sources(code)
        assert team_ids or page, code


def test_an_unknown_team_code_is_reported(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["refresh_cache.py", "--teams", "ENG,XYZ"])
    with pytest.raises(SystemExit):
        refresh_cache.main()
    assert "unknown team code: XYZ" in capsys.readouterr().err
