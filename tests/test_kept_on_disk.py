"""Slow squad calculations are done once and then read from disk
(`data/sources/kept_on_disk.py`), ahead of time where possible (`prepare.py`)."""

import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from rugby_sim.data.sources import kept_on_disk as kept
from rugby_sim.data.sources import master_catalog
from rugby_sim.data.sources import prepare as preparing
from rugby_sim.data.sources.missing_sources import remembered, source_missing


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An empty place for the results."""
    monkeypatch.setattr(kept, "_FOLDER", tmp_path / "prepared" / "this-version")
    kept._remove_older_versions.cache_clear()
    yield tmp_path / "prepared"
    kept._remove_older_versions.cache_clear()


def _counting_squad(calls, on_build=lambda: None):
    @kept.kept_on_disk
    def squad(code: str, season: str = "2026"):
        calls.append((code, season))
        on_build()
        return [f"{code} {season} player"]

    return squad


def test_the_second_call_reads_the_first_ones_result(folder):
    calls = []
    squad = _counting_squad(calls)
    assert not squad.is_kept("ENG")
    first = squad("ENG")
    assert squad.is_kept("ENG", season="2026")  # the same call, written another way
    first.append("signed afterwards")
    assert squad("ENG", "2026") == ["ENG 2026 player"], "every caller gets an own copy"
    assert squad("ENG", "2025") == ["ENG 2025 player"]
    assert calls == [("ENG", "2026"), ("ENG", "2025")]


def test_nobody_waits_for_a_missing_source_but_it_is_tried_again_later(folder, monkeypatch):
    """One minute without a connection must not leave holes for good, and it must not hold
    up everybody who wants the squad afterwards either."""
    downloads, unreachable = [], {"ENG"}

    @remembered
    def download(code: str):
        downloads.append(code)
        if code in unreachable:
            source_missing()
            return "nothing"
        return f"{code} data"

    @kept.kept_on_disk
    def squad(code: str):
        return [download(code)]

    @kept.kept_on_disk
    def competition(*codes):
        return [squad(code) for code in codes]

    for _ in range(2):  # the second time everything is there, also after a restart
        assert competition("ENG", "FRA") == [["nothing"], ["FRA data"]]
        assert competition("FRA", "ITA") == [["FRA data"], ["ITA data"]]
        assert squad("ENG") == ["nothing"]
        download.cache_clear()
    assert sorted(downloads) == ["ENG", "FRA", "ITA"]
    assert not kept.something_to_try_again(), "not within the hour"

    monkeypatch.setattr(kept, "TRY_AGAIN_AFTER_S", -1)
    assert competition("ENG", "FRA") == [["nothing"], ["FRA data"]] and squad.is_kept("ENG")
    assert sorted(downloads) == ["ENG", "FRA", "ITA"], "whoever wants a squad gets what is there"

    unreachable.clear()
    assert kept.something_to_try_again()
    with kept.trying_again():
        assert not squad.is_kept("ENG") and squad.is_kept("FRA"), "only what lacks the source is affected"
        competition("ENG", "FRA")
    assert sorted(downloads) == ["ENG", "ENG", "FRA", "ITA"]
    assert competition("ENG", "FRA") == [["ENG data"], ["FRA data"]] and squad("ENG") == ["ENG data"]
    assert not kept.something_to_try_again()


def test_requests_for_the_same_squad_wait_for_the_first_one(folder):
    """Six team panels used to work out the same table six times over."""
    calls = []
    squad = _counting_squad(calls, on_build=lambda: time.sleep(0.05))
    with ThreadPoolExecutor(6) as threads:
        results = list(threads.map(lambda _: squad("ENG"), range(6)))
    assert calls == [("ENG", "2026")]
    assert results == [["ENG 2026 player"]] * 6


def test_a_damaged_file_and_an_older_version_are_replaced(folder):
    older = folder / "older-version" / "squads"
    older.mkdir(parents=True)
    calls = []
    squad = _counting_squad(calls)
    squad("ENG")
    assert not older.parent.exists()
    (file,) = folder.rglob("*.pickle")
    file.write_bytes(b"half a file")
    assert squad("ENG") == ["ENG 2026 player"]
    assert len(calls) == 2


def test_preparing_works_out_only_what_is_missing(folder, monkeypatch):
    monkeypatch.setattr(preparing, "ProcessPoolExecutor", ThreadPoolExecutor)  # quicker to start
    calls, workers = [], set()
    squad = _counting_squad(calls, on_build=lambda: workers.add(threading.get_ident()))
    squad("ENG")

    @kept.kept_on_disk
    def broken(code: str):
        calls.append(("broken", code))
        raise ValueError("no squads page")

    for _ in range(2):  # the broken one is not tried again
        preparing.prepare([[(squad, ("ENG",)), (broken, ("FRA",)), (squad, ("FRA",))], [(squad, ("ITA",))]])
    assert sorted(calls) == [("ENG", "2026"), ("FRA", "2026"), ("ITA", "2026"), ("broken", "FRA")]
    assert squad.is_kept("FRA") and squad.is_kept("ITA") and not broken.is_kept("FRA")
    assert threading.get_ident() in workers and len(workers) > 1, "the missing ones are not worked out by the caller"


def test_the_catalog_is_kept_as_a_whole(folder, monkeypatch):
    """It is made of more than a thousand kept squads. Where a virus scanner looks into
    every file that is opened, reading them one by one takes a quarter of a minute."""
    opened = []
    monkeypatch.setattr(master_catalog, "POOLS", {"ENG": lambda: opened.append("ENG") or ["an English player"]})
    for parts, empty in {"CLUB_POOLS": {}, "DREAM_TEAM_SQUADS": {}, "_TOURNAMENTS": [], "_UNCAPPED": [], "_UNIONS": []}.items():
        monkeypatch.setattr(master_catalog, parts, empty)
    first, second = master_catalog._everybody(), master_catalog._everybody()
    assert "an English player" in second and len(first) == len(second)
    assert opened == ["ENG"]


@pytest.mark.parametrize("offline, happens", [("0", ["clubs", "catalog", "again"]), ("1", ["clubs", "catalog"])])
def test_the_app_tries_missing_sources_again_once_everything_else_is_ready(monkeypatch, offline, happens):
    happened = []
    monkeypatch.setenv("RUGBY_SIM_OFFLINE", offline)
    monkeypatch.setattr(master_catalog, "prepare_clubs", lambda seasons: happened.append("clubs"))
    monkeypatch.setattr(master_catalog, "get_master_catalog", lambda: happened.append("catalog"))
    monkeypatch.setattr(master_catalog, "something_to_try_again", lambda: True)
    monkeypatch.setattr(master_catalog, "in_a_process", lambda work: happened.append("again"))
    master_catalog._warm_up()
    assert happened == happens


# An app that is busy preparing squads: its one worker gives a sign of life
# twenty times a second, for half a minute at most.
BUSY_APP = """
import sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from rugby_sim.data.sources.prepare import _end_with_the_app

def work(sign_of_life):
    for beat in range(600):
        Path(sign_of_life).write_text(str(beat))
        time.sleep(0.05)

if __name__ == "__main__":
    with ProcessPoolExecutor(1, initializer=_end_with_the_app) as processes:
        list(processes.map(work, sys.argv[1:]))
"""


def test_the_workers_end_when_the_app_is_stopped(tmp_path):
    script, sign_of_life = tmp_path / "busy_app.py", tmp_path / "beat"
    script.write_text(BUSY_APP)
    root = Path(__file__).parents[1]
    app = subprocess.Popen([sys.executable, str(script), str(sign_of_life)], cwd=root, env={**os.environ, "PYTHONPATH": str(root)})
    try:
        _wait_until(sign_of_life.exists, 30)
    finally:
        app.kill()
        app.wait()

    def quiet() -> bool:
        before = sign_of_life.read_bytes()
        time.sleep(0.5)
        return sign_of_life.read_bytes() == before

    _wait_until(quiet, 10)


def _wait_until(true, seconds: float) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "waited in vain"
        time.sleep(0.05)
