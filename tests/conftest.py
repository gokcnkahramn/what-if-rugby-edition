"""Keeps a test run away from the player's own saves and from the network.

- Saves go to temporary folders, and every test has one of its own, so it never
  finds a game that another one has left.
- Every download fails straight away, also in worker processes, so a test can
  never pass or fail because of a website. Tests read the local data cache.

On a fresh clone the cache is still empty. Fill it once with
`RUGBY_SIM_TEST_NETWORK=1 python -m pytest`, which lets the tests download.
"""

import os
import tempfile
from pathlib import Path

import pytest

# Set while pytest is still loading this file, before any test module imports
# `rugby_sim`: some paths are read once, at import time. It is also the folder of
# the fixtures that belong to a whole module.
_SAVE_DIR = tempfile.TemporaryDirectory(prefix="rugby_sim_test_saves_")
os.environ["RUGBY_SIM_SAVE_DIR"] = _SAVE_DIR.name

if os.environ.get("RUGBY_SIM_TEST_NETWORK") != "1":
    os.environ["RUGBY_SIM_OFFLINE"] = "1"  # see rugby_sim/data/sources/online.py


@pytest.fixture(autouse=True)
def _own_saves(monkeypatch, tmp_path):
    monkeypatch.setenv("RUGBY_SIM_SAVE_DIR", str(tmp_path))


def pytest_collection_modifyitems(items):
    """Marks what took long when `scripts/run_tests.py --note-slow` last ran."""
    listed = Path(__file__).with_name("slow_tests.txt")
    slow = set(listed.read_text(encoding="utf-8").split()) if listed.exists() else set()
    for item in items:
        if f"{item.path.name}::{getattr(item, 'originalname', item.name)}" in slow:
            item.add_marker(pytest.mark.slow)


def pytest_unconfigure(config):
    _SAVE_DIR.cleanup()
