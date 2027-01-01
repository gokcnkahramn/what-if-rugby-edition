"""A packaged game on a new computer finds its squads and fixtures ready (`shipped_data.py`)."""

import shutil
import sys

import pytest

from rugby_sim import paths, shipped_data
from rugby_sim.data.sources import kept_on_disk


@pytest.fixture
def packaged(tmp_path, monkeypatch):
    """The folders of a packaged build and of the user who starts it for the first time."""
    shipped = tmp_path / "game/_internal/shipped_cache"
    for name, text in {"prepared/abc123/build_club_pool/BAT-2026.pickle": "squad", "team/25900.parquet": "matches"}.items():
        (shipped / name).parent.mkdir(parents=True)
        (shipped / name).write_text(text)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "game/_internal"), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user"))
    return paths.cache_root()


def test_the_first_start_puts_everything_where_the_game_looks_for_it(packaged, capsys):
    shipped_data.unpack()
    assert (packaged / "team/25900.parquet").read_text() == "matches"
    assert (packaged / "prepared" / kept_on_disk._version() / "build_club_pool/BAT-2026.pickle").read_text() == "squad"
    assert "only this once" in capsys.readouterr().out
    shipped_data.unpack()
    assert not capsys.readouterr().out


def test_what_the_user_has_already_stays(packaged):
    (packaged / "team").mkdir(parents=True)
    (packaged / "team/25900.parquet").write_text("newer")
    shipped_data.unpack()
    assert (packaged / "team/25900.parquet").read_text() == "newer"


def test_a_build_without_finished_squads_starts_as_well(packaged):
    shutil.rmtree(paths.shipped_cache() / "prepared")
    assert kept_on_disk._version()


def test_run_from_source_there_is_nothing_to_unpack(tmp_path, monkeypatch):
    monkeypatch.setattr(shipped_data, "cache_root", lambda: tmp_path)
    shipped_data.unpack()
    assert paths.shipped_cache() is None and not list(tmp_path.iterdir())
