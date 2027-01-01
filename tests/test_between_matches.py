"""What a competition remembers from one match to the next: tired legs, layoffs, and the team
as its manager has left it."""

import random

import pytest

from rugby_sim.data.sources.auto_draft import auto_draft_lineup
from rugby_sim.engine import MatchEngine
from rugby_sim.engine.results import PlayerMatchStats
from rugby_sim.engine.rules.replacements import PlannedChange
from rugby_sim.models import Position
from rugby_sim.tournament.fixtures import NextMatch
from rugby_sim.tournament import Tournament
from rugby_sim.tournament.availability import TournamentAvailability
from rugby_sim.tournament.team_sheet import TeamSheet
from tests.squads import empty_result, make_player, make_squad

US, THEM = "Ours", "Theirs"


def _squad(name, seed=1, each=2, level=66):
    """`each` players for every position, the first ones better than the others."""
    rng = random.Random(seed)
    return [make_player(f"{name} {position.value} {number}", position, rng, level - 6 * number)
            for number in range(each) for position in Position]


def _played(minutes, **fields):
    """A match of ours in which these players were on the field for so long."""
    result = empty_result(US, THEM, **fields)
    result.player_stats = [PlayerMatchStats(player, US, minutes=time) for player, time in minutes]
    return result


def _condition(availability, player, date=None):
    return availability.starting_condition(US, [player], date).get(id(player), 100.0)


@pytest.fixture
def player():
    one = _squad(US)[0]
    one.attributes.fitness = 70
    return one


# -- tired legs ----------------------------------------------------------------------------

def test_the_minutes_somebody_has_played_make_him_tired():
    first, second, third = players = _squad(US)[:3]
    for one in players:
        one.attributes.fitness = 70
    availability = TournamentAvailability()
    availability.record_match(_played([(first, 80), (second, 20), (third, 0)]))
    starter, replacement, spectator = (_condition(availability, one) for one in players)
    assert 91 <= starter <= 94 < replacement < spectator == 100


def test_who_plays_every_week_never_gets_fresh_and_a_week_off_helps(player):
    availability, seen = TournamentAvailability(), []
    for _ in range(12):
        availability.record_match(_played([(player, 80)]))
        seen.append(_condition(availability, player))
    assert seen == sorted(seen, reverse=True) and 84 <= seen[-1] <= 87
    availability.record_match(_played([]))
    assert seen[-1] + 5 < _condition(availability, player) < 95


def test_somebody_unfit_needs_more_time(player):
    unfit = _squad(US)[1]
    unfit.attributes.fitness = 40
    availability = TournamentAvailability()
    availability.record_match(_played([(player, 80), (unfit, 80)]))
    assert _condition(availability, unfit) < _condition(availability, player) - 2


def test_the_days_between_two_matches_count_where_they_are_known(player):
    availability = TournamentAvailability()
    availability.record_match(_played([(player, 80)]), "20260207")
    after = {days: _condition(availability, player, date) for days, date in ((5, "20260212"), (7, "20260214"), (35, "20260314"))}
    assert after[5] < after[7] < after[35] and after[35] > 99
    # The next competition of a season can begin before this one ends, and some have no dates.
    assert _condition(availability, player, "20260110") == _condition(availability, player) == after[7]


def test_a_real_fixture_list_knows_its_dates():
    squads = {name: _squad(name, seed) for seed, name in enumerate((US, THEM))}
    dates = []

    def pause(home, away, seed, **_):
        dates.append(tournament.current_date)
        tired = {id(player) for player in squads[US]} & set(home.condition)
        assert len(dates) == 1 or tired
        return MatchEngine(home.team, away.team, seed=seed).run()

    tournament = Tournament(squads=squads, my_team=US, pause_hook=pause)
    tournament.play_match(NextMatch(US, THEM, seed=1, date="20260207"))
    tournament.play_match(NextMatch(US, THEM, seed=2, date="20260214"))
    assert dates == ["20260207", "20260214"]


# -- layoffs -------------------------------------------------------------------------------

def test_an_injury_costs_as_many_matches_as_it_says_and_a_red_card_one():
    hurt, sent_off, *others = squad = _squad(US)
    availability = TournamentAvailability()
    availability.record_match(empty_result(
        US, THEM, injured_players=[(US, hurt)], injury_details=[{"layoff_matches": 2}], carded_players=[(US, sent_off, "red")]))
    assert [(one.player, one.matches, one.reason) for one in availability.absences(US, squad)] == [
        (hurt, 2, "injury"), (sent_off, 1, "suspension")]
    assert availability.filter_available(US, squad) == others
    availability.record_match(empty_result("Third", "Fourth"))  # not one of ours
    availability.record_match(empty_result(THEM, US))
    assert [one.player for one in availability.absences(US, squad)] == [hurt] and availability.matches_remaining(US, hurt) == 1
    availability.record_match(empty_result(US, "Third"))
    assert availability.filter_available(US, squad) == squad


def test_after_an_injury_somebody_needs_time_after_a_suspension_he_does_not(player):
    sent_off = _squad(US)[1]
    availability = TournamentAvailability()
    availability.record_match(_played([], injured_players=[(US, player)], injury_details=[{"layoff_matches": 1}],
                                      carded_players=[(US, sent_off, "red")]))
    availability.record_match(_played([]))
    assert 78 <= _condition(availability, player) <= 86 and _condition(availability, sent_off) == 100
    availability.record_match(_played([]))  # he didn't have to play
    assert _condition(availability, player) > 89


def test_who_is_hurt_in_a_match_between_two_other_teams_misses_the_next(monkeypatch):
    monkeypatch.setattr("rugby_sim.engine.old.personnel.P_INJURY_PER_DRIVE", 0.1)
    monkeypatch.setattr("rugby_sim.engine.rules.injuries.INJURY_SEVERITY_TIERS", (("muscle strain", 1.0, 1),))
    tournament = Tournament(squads={US: _squad(US, 1), THEM: _squad(THEM, 2)})
    result = tournament.play_match(NextMatch(US, THEM, seed=11))
    hurt = [player for team, player in result.injured_players if team == US]
    named = tournament._names_its_team(US)
    assert hurt and not {id(player) for player in hurt} & {id(player) for player in named.team.lineup.matchday_squad()}
    assert {id(absence.player) for absence in named.absent} == {id(player) for player in hurt}


def test_with_too_few_left_somebody_hurt_has_to_play():
    squad = _squad(US, each=1)
    tournament = Tournament(squads={US: squad})
    for player in squad[:3]:
        tournament.availability.sideline(US, player, 2, "injury")
    named = tournament._names_its_team(US)
    assert len(named.team.lineup.starters) == 15 and named.absent == []


def test_a_squad_without_anybody_is_refused():
    with pytest.raises(ValueError, match="sidelined"):
        Tournament(squads={US: []})._names_its_team(US)


# -- the team ------------------------------------------------------------------------------

def _names(lineup):
    return [slot.player.name for slot in lineup.starters.values()], [player.name for player in lineup.bench]


def _change(lineup, position, player):
    """As a manager does it before a match: the two change places."""
    after = auto_draft_lineup([], keep=lineup)
    after.starters, after.bench = dict(lineup.starters), list(lineup.bench)
    outgoing = after.starters[position].player
    after.set_starter(position, player)
    after.bench = [outgoing if one is player else one for one in after.bench]
    return after


def test_the_team_stays_as_its_manager_has_left_it():
    squad = _squad(US, each=3)
    sheet = TeamSheet()
    proposed = sheet.lineup_from(squad)
    assert _names(proposed) == _names(auto_draft_lineup(squad))
    second_choice = next(player for player in squad if player.name == f"{US} Fullback 2")
    played = _change(proposed, Position.FULLBACK, second_choice)
    sheet.learn(proposed, played)
    again = sheet.lineup_from(squad, {id(second_choice): 60.0})  # however tired he is
    assert _names(again) == _names(played) and again.captain is played.captain


def test_who_is_back_gets_his_shirt_again():
    squad = _squad(US, each=3)
    sheet = TeamSheet(auto_draft_lineup(squad))
    full = _names(sheet.lineup_from(squad))
    out = {sheet.lineup_from(squad).starters[position].player.name for position in (Position.HOOKER, Position.FLY_HALF)}
    without = [player for player in squad if player.name not in out]
    proposed = sheet.lineup_from(without)
    assert len(proposed.starters) == 15 and len(proposed.bench) == 8 and not out & {name for names in _names(proposed) for name in names}
    unchanged = [position for position in Position if position not in (Position.HOOKER, Position.FLY_HALF)]
    assert all(proposed.starters[position].player.name in full[0] for position in unchanged)
    sheet.learn(proposed, proposed)
    assert _names(sheet.lineup_from(squad)) == full


def test_a_change_the_manager_makes_while_somebody_is_out_stays():
    squad = _squad(US, each=3)
    sheet = TeamSheet(auto_draft_lineup(squad))
    regular = sheet.lineup_from(squad).starters[Position.FULLBACK].player
    proposed = sheet.lineup_from([player for player in squad if player is not regular])
    third = next(player for player in squad if player.name == f"{US} Fullback 2")
    sheet.learn(proposed, _change(proposed, Position.FULLBACK, third))
    assert sheet.lineup_from(squad).starters[Position.FULLBACK].player is third


def test_one_line_up_for_every_match_only_changes_for_those_who_are_out():
    team = make_squad(US, 1)
    tournament = Tournament(teams={US: team, THEM: make_squad(THEM, 2)})
    assert _names(tournament._names_its_team(US).team.lineup) == _names(team.lineup)
    hooker = team.lineup.starters[Position.HOOKER].player
    tournament.availability.sideline(US, hooker, 1, "injury")
    named = tournament._names_its_team(US)
    assert named.team.lineup.starters[Position.HOOKER].player in team.lineup.bench and named.absent[0].player is hooker
    tournament.play_match(NextMatch(US, THEM, seed=1))
    assert _names(tournament._names_its_team(US).team.lineup) == _names(team.lineup)
    assert tournament._names_its_team(US).condition


def test_the_plan_belongs_to_the_seats():
    sheet = TeamSheet()
    sheet.plan = [PlannedChange(0, Position.HOOKER, 50)]
    assert sheet.plan[0].seat == 0 and TeamSheet().plan == []
