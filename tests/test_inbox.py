"""What a manager reads between two matches."""

from types import SimpleNamespace

from rugby_sim.career.career import Career, News
from rugby_sim.career.inbox import inbox
from rugby_sim.career.market import transfer_line
from rugby_sim.tournament.season import SeasonSession
from rugby_sim.tournament.season_plan import SeasonFixtureBlock
from tests.small_season import make_pool
from tests.squads import empty_result

ME = "Reds"


def _season(*results, winner=None, **fields) -> SeasonSession:
    block = SeasonFixtureBlock("real_club", "urc", "URC 2025", [ME, "Blues"])
    session = SeasonSession("RED", 2025, [block], Career(), team_kind="club", my_team=ME, **fields)
    session.parts.append(SimpleNamespace(block=block, results=list(results), winner=winner))
    return session


def _match(day: int, ours: int = 10, theirs: int = 3, **fields):
    result = empty_result(ME, "Blues", score_home=ours, score_away=theirs, **fields)
    result.date = f"202509{day:02d}"
    return result


def _titles(session, kind: str) -> list:
    return [message.title for message in inbox(session) if message.kind == kind]


def test_every_match_has_a_message_and_the_latest_comes_first():
    assert _titles(_season(_match(1), _match(8, 3, 10), _match(15, 7, 7)), "match") == [
        "Draw against Blues, 7–7", "Defeat against Blues, 3–10", "Win against Blues, 10–3"]


def test_who_is_hurt_and_when_he_is_back():
    hurt, sent_off = make_pool(ME)[:2]
    first = _match(1, injured_players=[(ME, hurt), ("Blues", sent_off)], carded_players=[(ME, sent_off, "red")],
                   injury_details=[{"type": "ankle sprain", "layoff_matches": 2}, {"type": "knock", "layoff_matches": 3}])
    told = _season(first, _match(8), _match(15))
    assert sorted(_titles(told, "out")) == sorted([f"{hurt.name} misses 2 matches", f"{sent_off.name} misses the next match"])
    back = [(message.title, message.day) for message in inbox(told) if message.kind == "back"]
    assert back == [(f"{hurt.name} is fit again", "20250915"), (f"{sent_off.name} is fit again", "20250908")]


def test_a_title_is_told_by_its_winner():
    assert _titles(_season(_match(1), winner=ME), "title") == ["You have won the URC 2025!"]
    assert _titles(_season(_match(1), winner="Blues"), "title") == ["Blues won the URC 2025"]


def test_what_happened_in_the_summer_comes_before_the_first_match():
    came, stayed, went, left = make_pool(ME)[:4]
    for player in (came, stayed, went, left):
        player.salary, player.contract_years_left = 90_000, 2
    session = _season(_match(1), transfer_log=[
        transfer_line(came, "", ME), transfer_line(stayed, ME, ME), transfer_line(went, ME, "Blues", 50_000), transfer_line(left, ME, ""),
        transfer_line(came, "Blues", "Greens")])
    session.career.news.append(News("Somebody has retired", ""))
    assert sorted(_titles(session, "deal")) == sorted([
        f"{came.name} signs for 2 years", f"{stayed.name} stays for 2 more years", f"{went.name} goes to Blues", f"{left.name} leaves the club"])
    told = inbox(session)
    assert told[0].kind == "match" and all(message.day == "" for message in told[1:])
    assert "They pay £50,000." in [message.words for message in told]
