"""A match counts for more against a strong opponent, and a short season is mixed
with an earlier one."""

import pandas as pd
import pytest

from rugby_sim.data.sources.match_history import THIN_SAMPLE_MATCHES, MatchHistory, opponent_quality_weight


def _history(matches):
    """`matches`: (date, opponent, carries, goal kicking percentage)."""
    return MatchHistory(pd.DataFrame([
        {
            "name": "Test Prop", "team": "England", "team_id": "t1", "competition_id": "c1", "game_date": date,
            "team_vs": opponent, "position": "Prop", "carries": carries, "kick_percent_success": kicking,
        }
        for date, opponent, carries, kicking in matches
    ]))


def test_opponent_quality_weight_rewards_a_tier1_opponent_over_a_minnow():
    assert opponent_quality_weight("New Zealand") > opponent_quality_weight("Namibia")
    assert opponent_quality_weight("Some Club Side") == 1.0


def test_season_totals_weigh_each_match_by_the_opponent():
    history = _history([("20260101", "New Zealand", 10, 0.8), ("20260201", "Namibia", 10, 0.6)])
    form = history.form("2026", [0, 1])
    assert form.matches == 2
    assert form.stats["carries"] == pytest.approx(
        10 * opponent_quality_weight("New Zealand") + 10 * opponent_quality_weight("Namibia"))
    assert form.stats["kick_percent_success"] == pytest.approx(0.7)  # a rate: averaged, never weighted


def test_a_short_season_is_mixed_with_the_last_full_one():
    """Three of the six matches a season needs: this year and the last full
    one count half each, and a year without enough matches is skipped."""
    full = [(f"2023{month:02d}01", "Some Club Side", 10, 0.5) for month in range(1, THIN_SAMPLE_MATCHES + 1)]
    history = _history(
        full + [("20240101", "Some Club Side", 99, 0.0)] + [(f"20250{m}01", "Some Club Side", 4, 0.9) for m in (1, 2, 3)])
    form = history.form("2025", list(range(len(history.seasons))))
    assert form.matches == 3
    assert form.stats["carries"] / form.matches == pytest.approx((4 + 10) / 2)
    assert form.stats["kick_percent_success"] == pytest.approx((0.9 + 0.5) / 2)
    assert history.form("2022", [0]) is None
