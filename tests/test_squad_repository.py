import json
from dataclasses import replace

import pytest

from rugby_sim.data import ENGLAND_SAMPLE
from rugby_sim.data.squad_repository import load_team, save_team, team_from_dict, team_to_dict
from rugby_sim.models import Lineup, Team


def _team():
    lineup = Lineup()
    for p in ENGLAND_SAMPLE:
        lineup.set_starter(p.natural_position, p)
    lineup.captain = ENGLAND_SAMPLE[0]
    lineup.add_bench(replace(ENGLAND_SAMPLE[1], name="Second Hooker"))
    return Team(name="England", short_code="ENG", lineup=lineup)


def test_round_trip_preserves_lineup_bench_and_captain():
    team = _team()
    data = team_to_dict(team)
    restored = team_from_dict(data)

    assert restored.name == team.name
    assert len(restored.lineup.starters) == len(team.lineup.starters)
    for position, slot in team.lineup.starters.items():
        assert restored.lineup.starters[position].player.name == slot.player.name
        assert restored.lineup.starters[position].player.attributes.as_dict() == slot.player.attributes.as_dict()
    assert restored.lineup.captain.name == team.lineup.captain.name
    assert [p.name for p in restored.lineup.bench] == [p.name for p in team.lineup.bench]
    assert restored.lineup.validate() == []


def test_save_and_load_file_round_trip(tmp_path):
    team = _team()
    path = tmp_path / "england.json"
    save_team(team, path)

    assert path.exists()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["format_version"] == 1

    restored = load_team(path)
    assert restored.name == "England"
    assert restored.lineup.validate() == []


def test_shared_player_only_serialized_once():
    team = _team()
    data = team_to_dict(team)
    # The captain is a starter as well: stored once and referenced twice.
    assert len(data["players"]) == len(team.lineup.starters) + len(team.lineup.bench)
    assert data["captain"] == data["starters"][team.lineup.captain.natural_position.value]


def _file(**changes) -> dict:
    return {**team_to_dict(_team()), **changes}


def _with_player(**changes) -> dict:
    data = _file()
    data["players"][3] = {**data["players"][3], **changes}
    return data


@pytest.mark.parametrize("data, problem", [
    (_file(name="<img src=x onerror=alert(1)>"), "the team's name can't contain"),
    (_file(short_code="<b>"), "short name can't contain"),
    (_with_player(name="Jo <script>"), "a player's name can't contain"),
    (_with_player(nation="x" * 101), "a nation's name is longer"),
    (_with_player(name=None), "a player's name is missing"),
    (_with_player(natural_position="Goalkeeper"), "Goalkeeper"),
    (_with_player(attributes={"pace": "fast"}), "fast"),
    (_file(bench=[99]), "not a team file"),
    (_file(bench=[0] * 9), "Bench is already full"),
    ({"name": "Empty"}, "not a team file"),
    ([], "not a team file"),
])
def test_a_wrong_file_is_refused_with_a_reason(data, problem):
    with pytest.raises(ValueError, match=problem):
        team_from_dict(data)


def test_names_people_really_have_are_fine():
    for name in ("Peter O'Mahony", 'Tendai "Beast" Mtawarira', "Louis Bielle-Biarrey", "Gaël Fickou", "Tom & Jerry XV"):
        assert team_from_dict(_with_player(name=name)).lineup.starters


def test_strengths_from_a_file_stay_on_the_scale():
    team = team_from_dict(_with_player(attributes={"pace": 5000, "strength": -5}))
    values = [slot.player.attributes for slot in team.lineup.starters.values()][3]
    assert 0 <= values.strength <= values.pace <= 100
