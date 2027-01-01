"""Verification for `rugby08_dataset.py` - real, individual 2007 EA Sports
Rugby 08 player ratings sourced from the already-published
`marnoux/rugby08-player-explorer` GitHub dataset. Unit tests use a small,
hand-built fake dataset (monkeypatched in, matching that repo's own real
`players.json` record shape - confirmed live this session) rather than a
live network pull in the suite itself; the last test confirms the wiring
into the squads without needing network access either."""

from rugby_sim.data.sources import rugby08_dataset
from rugby_sim.models.position import Position

FAKE_RECORDS = [
    {
        "id": "00235", "name": "B.O'Driscoll", "star": 1, "nat": "Irish", "pos": ["Centre"],
        "h": [71, 180], "w": [199, 90],
        "r": [98, 82, 85, 93, 97, 96, 89, 78, 39, 82, 80, 77, 18, 3, 9, 90, 72, 92, 95, 91, 98, 79, 100],
        "ss": "0111000000000", "ir": 3, "t": [["ireland", 13]],
    },
    {
        # A second, DIFFERENT real player who happens to share the same
        # "initial + surname" key as a fictional collision case below.
        "id": "99999", "name": "B.Smith", "nat": "English", "pos": ["Wing"],
        "h": [70, 178], "w": [190, 86],
        "r": [60] * 23, "ss": "0" * 13, "ir": 0, "t": [],
    },
    {
        "id": "88888", "name": "B.Smith", "nat": "Welsh", "pos": ["Fly Half"],
        "h": [68, 173], "w": [180, 82],
        "r": [70] * 23, "ss": "0" * 13, "ir": 0, "t": [],
    },
]


def _fake_players_by_key():
    by_key = {}
    for rec in FAKE_RECORDS:
        by_key.setdefault(rec["name"].strip().lower(), []).append(rec)
    return by_key


def _patch_dataset(monkeypatch):
    monkeypatch.setattr(rugby08_dataset, "_load_players_by_key", _fake_players_by_key)


def test_rugby08_key_builds_the_real_abbreviated_form():
    assert rugby08_dataset._rugby08_key("Brian O'Driscoll") == "b.o'driscoll"
    assert rugby08_dataset._rugby08_key("Denis Hickie") == "d.hickie"
    assert rugby08_dataset._rugby08_key("Madonna") is None  # no real surname to key off


def test_lookup_finds_a_real_player_by_name(monkeypatch):
    _patch_dataset(monkeypatch)
    rec = rugby08_dataset.lookup_rugby08_record("Brian O'Driscoll")
    assert rec is not None and rec["id"] == "00235"


def test_lookup_returns_none_for_a_name_not_in_the_dataset(monkeypatch):
    _patch_dataset(monkeypatch)
    assert rugby08_dataset.lookup_rugby08_record("Nobody Realname") is None


def test_lookup_disambiguates_a_real_name_collision_by_nationality(monkeypatch):
    _patch_dataset(monkeypatch)
    english = rugby08_dataset.lookup_rugby08_record("Bob Smith", nation="English")
    welsh = rugby08_dataset.lookup_rugby08_record("Bob Smith", nation="Welsh")
    assert english["id"] == "99999"
    assert welsh["id"] == "88888"
    # No nationality given: a documented, honest "first match wins" fallback.
    assert rugby08_dataset.lookup_rugby08_record("Bob Smith") in FAKE_RECORDS[1:]


def test_lookup_matches_a_demonym_form_nation_not_just_the_literal_string(monkeypatch):
    # Real bug, found building the 2008 Pacific Islanders pool: the
    # dataset's own "nat" field is demonym/adjective form ("Fijian"), while
    # every real caller passes the plain union display name ("Fiji") - a
    # single real candidate at that key was being thrown away by the
    # honest-mismatch fix above purely over this string-literal gap, not a
    # genuine different-person collision.
    monkeypatch.setattr(rugby08_dataset, "_load_players_by_key", lambda: {
        "k.ratu": [{"id": "1", "name": "K.Ratu", "nat": "Fijian", "r": [50] * 23}],
    })
    rec = rugby08_dataset.lookup_rugby08_record("Kameli Ratu", nation="Fiji")
    assert rec is not None and rec["id"] == "1"


def test_lookup_returns_none_when_nation_is_given_but_matches_no_candidate(monkeypatch):
    # Real bug, found while building the World Rugby Dream Team feature:
    # a modern player (e.g. "Jordie Barrett", NZL) colliding on the
    # abbreviated key with an unrelated real 2007/08-game player from a
    # DIFFERENT nation used to silently fall back to that stranger's
    # ratings instead of reporting "no real match" - `nation` is a real
    # disambiguation signal, so a genuine mismatch must return None, never
    # guess at the wrong real person.
    _patch_dataset(monkeypatch)
    assert rugby08_dataset.lookup_rugby08_record("Bob Smith", nation="New Zealand") is None


def test_rugby08_attributes_overlays_real_ratings_on_the_archetype_baseline(monkeypatch):
    _patch_dataset(monkeypatch)
    attrs = rugby08_dataset.rugby08_attributes(Position.OUTSIDE_CENTRE, "Brian O'Driscoll", nation="Irish")
    assert attrs is not None
    # Real, mapped fields match the fake record's own raw ratings exactly.
    assert attrs.pace == 85       # "speed", index 2
    assert attrs.acceleration == 93
    assert attrs.fitness == 92  # the game's "stamina"
    assert attrs.discipline == 90
    assert attrs.scrummaging == 18
    # What the game doesn't rate is an average outside centre's.
    assert 55 < attrs.offload < 85


def test_a_hookers_lineout_rating_is_his_throwing(monkeypatch):
    _patch_dataset(monkeypatch)
    hooker = rugby08_dataset.rugby08_attributes(Position.HOOKER, "Brian O'Driscoll", nation="Irish")
    other = rugby08_dataset.rugby08_attributes(Position.LOCK_1, "Brian O'Driscoll", nation="Irish")
    assert hooker.lineout_throwing == other.lineout_jumping


def test_rugby08_attributes_returns_none_for_an_unknown_player(monkeypatch):
    _patch_dataset(monkeypatch)
    assert rugby08_dataset.rugby08_attributes(Position.FULLBACK, "Nobody Realname") is None


def test_an_old_squad_is_rated_by_the_game_and_a_current_one_never(monkeypatch):
    from rugby_sim.data.sources import known_players
    _patch_dataset(monkeypatch)
    monkeypatch.setattr(known_players, "_registry_names", lambda: [])
    old = known_players.rate("Bob Smith", Position.LEFT_WING, nation="English", year=2007)
    assert old.source == "rugby08_dataset"
    assert known_players.rate("Bob Smith", Position.LEFT_WING, nation="English").source != "rugby08_dataset"
