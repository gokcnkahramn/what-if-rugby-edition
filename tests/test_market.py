"""The transfer windows: who can come and go, what the user's club can afford, and what the
other clubs do in the meantime."""

from collections import Counter

import pytest

from rugby_sim.career import whereabouts
from rugby_sim.career.career import Career
from rugby_sim.career.market import JOKER, SUMMER, Market, NotPossible
from rugby_sim.career.money import SALARY_CAP, buy_out_fee, cap_room
from rugby_sim.career.rivals import dealt_out, trade
from rugby_sim.career.seasons import first_season
from rugby_sim.career.whereabouts import NOWHERE, STOPPED, Clubs
from tests.small_season import CLUBS, ENTRIES, LEAGUE, MY_CLUB, MY_TEAM, NEW_PLAYER, make_pool, small_world

CAP = SALARY_CAP[LEAGUE]


@pytest.fixture(autouse=True)
def _four_clubs(monkeypatch):
    small_world(monkeypatch)


@pytest.fixture
def session():
    return first_season(MY_CLUB, "club", 2025, seed=3)


@pytest.fixture
def market(session) -> Market:
    return session.market


def _free(market):
    return next(player for player in market.targets() if not player.nation)


def _contracted(market):
    return next(player for player in market.targets() if player.contract_years_left and buy_out_fee(player) < market.career.budget)


def _sign(market, player, years: int = 1) -> None:
    assert market.offer(player, market.asks(player), years).accepted


# -- the first summer -------------------------------------------------------------------------

def test_a_new_manager_finds_everybody_under_contract(session, market):
    assert len(session.squad) == 30
    assert all(player.salary > 0 and 1 <= player.contract_years_left <= 3 for player in session.squad)
    assert market.room > 0 and session.career.budget > 0 and session.career.goal
    assert market.problem() is None


def test_everybody_else_is_on_the_market_once(session, market):
    keys = Counter(player.key for player in market.targets())
    assert max(keys.values()) == 1 and not keys.keys() & {player.key for player in session.squad}
    without = [player.name for player in market.targets() if not player.nation]
    assert len(without) == 15 and all(name.startswith(NEW_PLAYER) for name in without)
    assert {player.nation for player in market.targets()} == {*CLUBS[1:], ""}


# -- somebody comes ------------------------------------------------------------------------------

def test_somebody_without_a_club_costs_no_fee(session, market):
    player, money, room, asks = _free(market), session.career.budget, market.room, market.asks(_free(market))
    _sign(market, player, years=1)
    assert player in session.squad and player not in market.targets()
    assert (player.nation, player.salary, player.contract_years_left) == (MY_TEAM, asks, 1)
    assert (session.career.budget, market.room) == (money, room - asks)
    assert session.career.moved[player.key] == MY_TEAM
    assert session.transfer_log[-1] == {
        "player_name": player.name, "from_club": "", "to_club": MY_TEAM, "salary": asks, "years": 1, "fee": 0}


def test_somebody_under_contract_has_to_be_bought_out(session, market):
    player = _contracted(market)
    club, fee, money = player.nation, buy_out_fee(player), session.career.budget
    _sign(market, player)
    assert session.career.budget == money - fee and fee > 0
    assert player.key not in [one.key for one in market.clubs.squads[club]]
    assert session.transfer_log[-1]["from_club"] == club and session.transfer_log[-1]["fee"] == fee


def test_his_club_wants_more_than_i_have(session, market):
    session.career.budget = 0
    player = next(one for one in market.targets() if one.contract_years_left)
    with pytest.raises(NotPossible, match="transfer budget is £0"):
        market.offer(player, 10 ** 5, 1)


def test_nobody_can_be_signed_over_the_cap(market):
    with pytest.raises(NotPossible, match="more than your salary cap has left"):
        market.offer(_free(market), market.room + 1000, 1)


def test_an_offer_that_is_too_low_is_answered_with_what_he_wants_and_that_is_enough(market):
    player = _free(market)
    answer = market.offer(player, int(market.asks(player) * 0.8), 2)
    assert not answer.accepted and answer.asks and not answer.is_over
    assert market.offer(player, answer.asks, 2).accepted


def test_who_has_had_enough_of_it_does_not_talk_any_more(market):
    player = _free(market)
    while not market.offer(player, 1000, 1).is_over:
        pass
    with pytest.raises(NotPossible, match="won't talk to you"):
        market.offer(player, market.room, 1)


def test_there_is_a_limit_for_foreign_players(monkeypatch):
    session = first_season(MY_CLUB, "club", 2025)
    market = session.market
    monkeypatch.setattr(type(market), "quota", {"have": 3, "limit": 3, "home": "IRE"})
    monkeypatch.setattr("rugby_sim.career.market.has_room_for", lambda *args: False)
    with pytest.raises(NotPossible, match="You have 3 foreign players"):
        market.offer(_free(market), 10 ** 5, 1)


# -- somebody stays, or goes ------------------------------------------------------------------------

def test_a_new_contract_for_one_of_mine(session, market):
    player = session.squad[0]
    player.contract_years_left = 0
    room, asks = market.room, market.asks(player)
    assert market.ran_out() == [player]
    _sign(market, player)
    assert market.ran_out() == [] and market.room == room - asks
    assert len(session.squad) == 30
    assert (session.transfer_log[-1]["from_club"], session.transfer_log[-1]["to_club"]) == (MY_TEAM, MY_TEAM)


def test_whose_contract_is_over_leaves_when_the_season_begins(session, market):
    first, second = session.squad[:2]
    first.contract_years_left = second.contract_years_left = 0
    market.close()
    assert len(session.squad) == 28 and first not in session.squad
    assert session.career.moved[first.key] == NOWHERE and session.career.window is None


def test_all_contracts_that_are_over_are_renewed_as_far_as_the_cap_allows(session, market):
    best, second, third = sorted(session.squad, key=lambda player: -player.best_rating)[:3]
    for player in (best, second, third):
        player.contract_years_left = 0
    next(one for one in session.squad if one.contract_years_left).salary += market.room - market.asks(best, 2) - market.asks(second, 2)
    assert market.renew_all() == 2 and market.ran_out() == [third]
    assert market.room == 0 and best.contract_years_left == second.contract_years_left == 2


def test_another_club_buys_one_of_mine(session, market):
    player, money = session.squad[3], session.career.budget
    offer = market.find_a_buyer(player)
    assert offer is market.find_a_buyer(player)  # a second call changes nothing
    market.sell(player)
    assert player not in session.squad and session.career.budget == money + offer.fee
    assert session.career.moved[player.key] == offer.club in CLUBS[1:]
    assert next(one.nation for one in market.targets() if one.key == player.key) == offer.club  # he could be bought back
    assert not any(one.key == player.key for one in market.window.offers)
    with pytest.raises(NotPossible, match="Nobody has made an offer"):
        market.sell(session.squad[0])


def test_who_is_sent_away_gets_half_of_what_is_left_of_his_contract(session, market):
    player, money = session.squad[0], session.career.budget
    player.salary, player.contract_years_left = 50_000, 2
    market.let_go(player)
    assert session.career.budget == money - 50_000 and player not in session.squad
    assert player.key in [one.key for one in market.clubs.without]
    session.career.budget = 0
    with pytest.raises(NotPossible, match="paid off"):
        market.let_go(next(one for one in session.squad if buy_out_fee(one)))


def test_the_marquee_player_makes_room_under_the_cap_and_there_is_only_one(session, market):
    one, other = session.squad[:2]
    room = market.room
    market.choose_marquee(one)
    assert market.room == room + one.salary
    market.choose_marquee(other)
    assert [player.is_marquee for player in session.squad[:3]] == [False, True, False]
    market.choose_marquee(None)
    assert market.room == room


def test_a_season_needs_23_players_and_a_squad_the_club_can_pay(session, market):
    session.squad[0].salary += CAP
    assert "more than the salary cap" in market.problem()
    del session.squad[22:]
    assert "You need 23 players under contract, and you have 22" in market.problem()


# -- in the middle of a season --------------------------------------------------------------------------

def test_in_the_middle_of_a_season_one_player_without_a_club_may_come(session):
    session.market.close()
    market = Market.opened(JOKER, ENTRIES[0], session.squad, session.market.clubs, session.career, session.transfer_log)
    assert all(not player.nation for player in market.targets())
    for forbidden in (lambda: market.offer(session.squad[0], 10 ** 5, 1), lambda: market.find_a_buyer(session.squad[0]),
                      lambda: market.let_go(session.squad[0])):
        with pytest.raises(NotPossible, match="one player without a club"):
            forbidden()
    _sign(market, _free(market))
    with pytest.raises(NotPossible, match="one player without a club"):
        market.offer(_free(market), 10 ** 5, 1)
    assert market.close() == []


# -- the others -------------------------------------------------------------------------------------------

def test_the_others_trade_too_and_keep_to_their_cap(market):
    clubs, before = market.clubs, {name: len(squad) for name, squad in market.clubs.squads.items()}
    moves = [move for seed in range(6) for move in trade(clubs, MY_TEAM, seed)]
    assert moves
    for move in moves:
        assert MY_TEAM not in (move.from_club, move.to_club) and move.from_club != move.to_club
    where = Counter(player.key for squad in clubs.squads.values() for player in squad)
    assert max(where.values()) == 1
    assert sum(before.values()) + sum(not move.from_club for move in {move.player.key: move for move in moves}.values()) >= sum(where.values())
    assert all(cap_room(clubs.squads[name], LEAGUE) >= 0 for name in CLUBS[1:])


def test_the_same_game_has_the_same_trades_and_another_one_has_others():
    def moves(seed):
        return [(move.player.key, move.to_club) for move in trade(Clubs(2025, {}), MY_TEAM, seed)]
    assert moves(1) == moves(1)
    assert len({str(moves(seed)) for seed in range(5)}) > 1


def test_dealt_out_anew_every_other_club_gets_as_many_of_a_position():
    clubs = Clubs(2025, {})
    places = dealt_out(clubs, LEAGUE, MY_TEAM, 5)
    assert set(places.values()) == set(CLUBS[1:]) and len(places) == 90
    after = Clubs(2025, places)
    assert {name: len(after.squads[name]) for name in CLUBS} == dict.fromkeys(CLUBS, 30)
    moved = sum(name not in player.name for name in CLUBS[1:] for player in after.squads[name])
    assert moved > 30
    for name in CLUBS[1:]:
        assert max(Counter(player.natural_position for player in after.squads[name]).values()) == 2


def test_dealt_out_anew_the_market_shows_them_where_they_are_now():
    session = first_season(MY_CLUB, "club", 2025, seed=5, dealt_out_anew=True)
    assert all(MY_TEAM in player.name for player in session.squad)
    assert all(session.career.moved.get(player.key) == player.nation for player in session.market.targets() if player.nation)


# -- who is where --------------------------------------------------------------------------------------------

def test_what_has_happened_in_the_game_comes_before_what_really_did():
    one, other, third = make_pool(CLUBS[1])[:3]
    clubs = Clubs(2025, {one.key: CLUBS[2], other.key: NOWHERE, third.key: STOPPED})
    assert one.key in [player.key for player in clubs.squads[CLUBS[2]]]
    assert other.key in [player.key for player in clubs.without]
    everywhere = {player.key for player in clubs.on_the_market()}
    assert third.key not in everywhere and {one.key, other.key} <= everywhere


def test_who_really_came_to_my_club_has_to_be_asked_but_not_the_young_ones(monkeypatch):
    """The made-up players of this club are new in 2025, none of them was anywhere in 2024."""
    new = {f"{MY_TEAM} {number}" for number in ("young", "grown up")}

    def pool(season):
        players = make_pool(MY_TEAM)
        if season == "2025":
            for player, name in zip(extra := make_pool("New")[:2], sorted(new)):
                player.name = name
            players += extra
        return players

    monkeypatch.setitem(whereabouts.CLUB_POOLS, MY_CLUB, lambda season: pool(season))
    monkeypatch.setattr(whereabouts, "age_in", lambda player, year: 19 if "young" in player.name else 27)
    clubs = Clubs(2025, {}, MY_TEAM, [player.key for player in make_pool(MY_TEAM)])
    assert [player.name for player in clubs.academy] == [f"{MY_TEAM} young"]
    [grown_up] = [player for player in clubs.without if player.key in clubs.wanted_to_come]
    assert grown_up.name == f"{MY_TEAM} grown up"
    assert grown_up.key not in {move.player.key for seed in range(5) for move in trade(clubs, MY_TEAM, seed)}


def test_a_club_keeps_the_money_of_the_league_it_has_moved_to():
    clubs = Clubs(2025, {}, places={"Nobody": "Somebody"})
    assert clubs.league_of == dict.fromkeys(CLUBS, LEAGUE)


def test_a_summer_goes_on_where_it_was(session, market):
    """After the game was closed."""
    player = _free(market)
    refused = market.offer(player, int(market.asks(player) * 0.8), 1)
    again = Market(ENTRIES[0], session.squad, Clubs(2025, session.career.moved, MY_TEAM, [one.key for one in session.squad]),
                   session.career, session.transfer_log)
    same = next(one for one in again.targets() if one.key == player.key)
    assert again.asks(same) <= refused.asks and again.window.kind == SUMMER
    assert {one.key for one in again.targets()} == {one.key for one in market.targets()}


def test_every_career_is_its_own():
    assert Career().moved is not Career().moved
