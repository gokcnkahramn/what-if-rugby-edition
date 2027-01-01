from collections import Counter

from rugby_sim.data import LEGENDS, POOLS
from rugby_sim.data.national_teams.barbarians import get_pool as barbarians_pool
from rugby_sim.data.national_teams.wales import get_pool as wales_pool
from rugby_sim.data.sources.attribute_mapping import map_stats_to_attributes, peer_evidence, scale_to_union_strength
from rugby_sim.data.sources.position_mapping import positions_played
from rugby_sim.models.attributes import Attributes
from rugby_sim.models.position import Position

TIER2_CODES = ["GEO", "ROU", "ESP", "POR", "SAM", "TGA", "USA", "CAN", "URU", "CHI", "NAM"]


def assert_nobody_is_listed_twice(pool, label=""):
    names = Counter(p.key for p in pool)
    twice = [p.name for p in pool if names[p.key] > 1]
    assert not twice, f"{label}{twice}"


def test_build_union_pool_never_mislabels_a_fallback_season_as_the_requested_one():
    # Real bug, found while investigating 2027 tournament support: a season
    # with no real rows at all (e.g. a future, not-yet-played one like
    # "2027") makes `build_union_pool` silently fall back to the latest
    # season that DOES have real rows - but it used to label the result
    # with the REQUESTED season's era/notes regardless, so "2027" data was
    # actually last year's stats wearing a fake "'27" tag. Every player
    # returned for a season nothing real exists for yet must carry the
    # REAL season the data came from.
    from rugby_sim.data.sources.pool_builder import build_union_pool

    pool = build_union_pool("ENG", season="2027")
    assert pool
    for p in pool:
        assert p.era != "'27"
        assert "2027" not in p.notes


def test_tier2_pools_are_all_populated():
    # Each Tier 2 union (2027 Rugby World Cup picture) must resolve a usable,
    # full-size 2026 pool via the rugbydata+Wikipedia merge. Portugal's
    # Wikipedia squad lists a few utility players once per position group.
    for code in TIER2_CODES:
        pool = POOLS[code]()
        assert len(pool) >= 20, f"{code} returned a suspiciously small pool ({len(pool)})"
        assert_nobody_is_listed_twice(pool, label=f"{code}: ")
        assert all(p.era == "'26" for p in pool), f"{code} pool isn't all tagged 2026"


def test_wikipedia_squad_parse_dedupes_repeated_entries():
    from rugby_sim.data.sources.wikipedia_squad import parse_current_squad

    wikitext = """
==Players==
===Current squad===
{{nat rs player|pos=LK|name={{sortname|Alex|Example}}|age=1|caps=5|club=X}}
{{nat rs player|pos=FL|name={{sortname|Alex|Example}}|age=1|caps=5|club=X}}
{{nat rs player|pos=HK|name={{sortname|Sam|Other}}|age=1|caps=2|club=Y}}
==Coaches==
"""
    entries = parse_current_squad(wikitext)
    names = [e["name"] for e in entries]
    assert names == ["Alex Example", "Sam Other"]


def test_union_pool_has_no_duplicate_player_names():
    # Regression test: rugbydata occasionally tracks the same real person
    # under two different player_ids (confirmed for Wales's Ellis Mee -
    # 6 caps under one id, 1 under another). build_union_pool must collapse
    # these to a single entry (keeping the one with more caps) so a drafted
    # lineup can never end up with "the same player" in two slots.
    pool = wales_pool(season="2026")
    assert_nobody_is_listed_twice(pool, label="Wales: ")


def test_legends_are_plentiful_and_not_in_any_nation_pool():
    assert len(LEGENDS) >= 20
    assert all(p.data_source == "manual" for p in LEGENDS)
    assert all(p.era for p in LEGENDS)  # every legend must be dated
    names = [p.name for p in LEGENDS]
    assert len(names) == len(set(names))
    # Legends must never leak into a real union's own pool.
    assert "LEG" not in POOLS
    legend_names = set(names)
    nzl_names = {p.name for p in POOLS["NZL"]()}
    assert not (legend_names & nzl_names)


def test_full_hof_roster_covers_most_of_the_wikipedia_category():
    from rugby_sim.data.legends import CURATED_LEGENDS, get_all_legends

    all_legends = get_all_legends()
    # The HoF category has 190 members; many are teams/tours/administrators/
    # commentators with no playing infobox (filtered out automatically), or
    # have a career too old/sparse to parse a position+nation from. ~95 real
    # extra players on top of the curated 32 is the actual, verified yield.
    assert len(all_legends) >= len(CURATED_LEGENDS) + 60
    names = [p.name for p in all_legends]
    assert len(names) == len(set(names))
    assert all(p.era for p in all_legends)
    assert all(p.data_source in ("manual", "hof_archetype") for p in all_legends)
    # A curated (hand-tuned) entry must win over its scraped counterpart.
    lomu = next(p for p in all_legends if p.name == "Jonah Lomu")
    assert lomu.data_source == "manual"


def test_barbarians_pool_is_manual_and_populated():
    pool = barbarians_pool()
    assert len(pool) >= 8
    assert all(p.data_source == "manual" for p in pool)
    assert all(p.era == "'26" for p in pool)


def test_barbarians_pool_covers_every_position():
    # A real matchday-23 squad must have at least one real option per
    # position, or a lineup can't actually be built/validated.
    pool = barbarians_pool()
    covered = {p.natural_position for p in pool}
    missing = [pos for pos in Position if pos not in covered]
    assert not missing, f"Barbarians pool is missing: {missing}"
    names = [p.name for p in pool]
    assert len(names) == len(set(names))


def test_positions_come_from_the_labels_of_the_matches():
    assert positions_played(["number_eight", "back_sub"]) == (Position.NUMBER_8,)
    assert positions_played(["back_sub", None, ""]) == ()
    # A label for a pair means whichever side his other matches show ...
    assert positions_played(["prop"] * 10 + ["tighthead_prop"] * 20 + ["loosehead_prop"]) == (Position.TIGHTHEAD_PROP,)
    # ... and both if none of them does.
    assert positions_played(["lock"] * 3) == (Position.LOCK_1, Position.LOCK_2)
    # Now and then is not enough to be at home somewhere.
    assert positions_played(["fly_half"] * 20 + ["fullback"] * 6 + ["inside_centre"]) == (Position.FLY_HALF, Position.FULLBACK)


def test_a_label_from_the_wrong_half_of_the_team_is_ignored():
    """Tomos Williams, a scrum-half, is a number eight in a whole season of
    one provider."""
    labels = ["scrum_half"] * 39 + ["number_eight"] * 28 + ["back_row"] * 12
    assert positions_played(labels) == (Position.SCRUM_HALF,)
    assert positions_played(["lock"] * 25 + ["fullback"] * 7) == (Position.LOCK_1, Position.LOCK_2)


def _tackler(made: int, missed: int) -> dict:
    return {"tackles_made": made, "tackles_missed": missed}


def _tackling(stats: dict, peers: dict, matches: int = 10) -> int:
    return map_stats_to_attributes(stats, matches, Position.OPENSIDE_FLANKER, peers).tackling


def test_a_player_is_ranked_among_those_of_his_position():
    peers = peer_evidence([(_tackler(100, missed), 10) for missed in range(5, 45, 2)])
    ratings = [_tackling(_tackler(100, missed), peers) for missed in (5, 25, 43)]
    assert ratings[0] > ratings[1] + 5 > ratings[2] + 10
    # Three peers are no group to be ranked in: he counts as an average one.
    few = peer_evidence([(_tackler(100, missed), 10) for missed in (5, 25, 43)])
    assert _tackling(_tackler(100, 5), few) == _tackling(_tackler(100, 43), few)


def test_few_matches_prove_little():
    peers = peer_evidence([(_tackler(10, missed), 1) for missed in range(20)])
    assert _tackling(_tackler(10, 0), peers, matches=1) < _tackling(_tackler(100, 0), peers, matches=10)


def test_where_nobody_has_anything_to_show_everybody_is_average():
    """Statistics that a provider doesn't count used to make every player of a
    position the best in the world at them."""
    nobody_kicks = peer_evidence([({"kicks": 0}, 10)] * 30)
    prop = map_stats_to_attributes({"kicks": 0}, 10, Position.TIGHTHEAD_PROP, nobody_kicks)
    assert prop.kicking_game < 40


def test_one_scale_for_all_positions():
    """The best kicking prop is still no fly-half, whatever rank he has among
    the props."""
    kicks = peer_evidence([({"kicks": n}, 10) for n in range(30)])
    best_prop = map_stats_to_attributes({"kicks": 30}, 10, Position.LOOSEHEAD_PROP, kicks)
    worst_fly_half = map_stats_to_attributes({"kicks": 0}, 10, Position.FLY_HALF, kicks)
    assert best_prop.kicking_game < worst_fly_half.kicking_game


def test_a_weaker_union_never_gains_an_ability():
    prop = Attributes(kicking_game=12, scrummaging=80)
    scaled = scale_to_union_strength(prop, 0.4)
    assert scaled.kicking_game < 12 and scaled.scrummaging < 80
    assert scaled.versatility == prop.versatility


def test_attribute_mapping_stays_in_range():
    stats = {
        "tackles_made": 50, "tackles_missed": 5, "dominant_tackles": 10,
        "carries": 20, "metres_carried": 120, "line_breaks": 3,
        "clean_breaks": 2, "defenders_beaten": 8, "offloads": 4,
        "passes": 60, "turnovers_lost": 2, "kicks_from_hand": 10,
        "kick_percent_success": 0.8, "penalty_goals": 3, "conversion_goals": 5,
        "lineouts_won": 5, "total_lineouts": 12, "rucks_won": 20,
        "turnovers_won": 3, "penalties_conceded": 1, "yellow_cards": 0,
        "red_cards": 0,
    }
    attrs = map_stats_to_attributes(stats, 5, Position.FLY_HALF, {})
    assert attrs.goal_kicking > 60  # he kicks at goal
    for value in attrs.as_dict().values():
        assert 1 <= value <= 100
