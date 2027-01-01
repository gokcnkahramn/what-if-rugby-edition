"""Matches that take no time, for tests of everything around them."""

from __future__ import annotations

import random

from rugby_sim.engine.results import MatchResult, PlayerMatchStats, TeamMatchStats
from rugby_sim.tournament import tournament

SCORES = ((20, 13), (13, 20), (31, 10), (7, 40), (18, 18))


class DiceEngine:
    """Takes the place of `MatchEngine` in a competition."""

    def __init__(self, home, away, seed=None, decide_winner=False, **_setup):
        self.home, self.away, self.decide_winner = home, away, decide_winner
        self.dice = random.Random(f"{seed} {home.name} {away.name}")

    def run(self) -> MatchResult:
        ours, theirs = self.dice.choice(SCORES)
        result = MatchResult(self.home, self.away, ours + 3 * (self.decide_winner and ours == theirs), theirs)
        for team, score in ((self.home, result.score_home), (self.away, result.score_away)):
            result.stats[team.name] = TeamMatchStats(tries=score // 7)
            result.player_stats += [
                PlayerMatchStats(slot.player, team.name, slot.position, minutes=80) for slot in team.lineup.starters.values()]
        return result


def throw_dice(monkeypatch) -> None:
    monkeypatch.setattr(tournament, "MatchEngine", DiceEngine)
    monkeypatch.setattr(tournament.Tournament, "_legacy_rating_for", lambda self, name, team: 66.0)
