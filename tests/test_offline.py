"""Tests and measurements must not depend on a website."""

import re
import urllib.error
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from rugby_sim.data.sources.online import open_url

PACKAGE = Path(__file__).resolve().parent.parent / "rugby_sim"


def _is_refused(url: str) -> bool:
    try:
        open_url(url, timeout=1)
    except urllib.error.URLError as e:
        return "RUGBY_SIM_OFFLINE" in str(e)
    return False


def test_downloads_are_refused_here_and_in_worker_processes():
    assert _is_refused("https://example.org/")
    with ProcessPoolExecutor(1) as processes:
        assert processes.submit(_is_refused, "https://example.org/").result()


def test_there_is_no_other_way_to_the_internet():
    direct = re.compile(r"\burlopen\(|\burlretrieve\(|\brequests\.(get|post)\(")
    # `server_port.py` only asks this computer whether the game already runs.
    allowed = {"online.py", "server_port.py"}
    found = [f.name for f in PACKAGE.rglob("*.py") if f.name not in allowed and direct.search(f.read_text(encoding="utf-8"))]
    assert not found, f"use `open_url` of data/sources/online.py in {found}"
