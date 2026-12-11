"""Club-league calibration harness - same method as `calibrate_ratings.py`
(modal winner across `RUNS_PER_FIXTURE` seeded runs vs the real result), but
for a real domestic club league instead of a national competition, and run
TWICE per fixture: once with no `team_legacy_rating` at all (the old
behaviour - squad attributes only) and once with the new combined club
signal (`club_strength.club_legacy_rating` - squad quality + %capped
internationals + European Cup record) fed into `MatchEngine`. This answers
the actual question the new signal was built for: does it move the model
closer to picking real winners, not just "does it run".

Real scores aren't on `real_fixtures.RealFixture` (no score field in that
dataset view) - pulled instead from `rugby_data_client.fetch_team_matches`
per club (`score`/`team_vs_score`/`match_id`), joined back onto the real
regular-season fixture list by `match_id`.

Run: `python scripts/calibrate_club_ratings.py`
"""

from __future__ import annotations

from collections import Counter

from rugby_sim.data.sources.auto_draft import auto_draft_team
from rugby_sim.data.sources.club_pool_builder import build_club_pool
from rugby_sim.data.sources.club_registry import CLUBS_BY_CODE
from rugby_sim.data.sources.club_strength import club_legacy_rating
from rugby_sim.data.sources.rugby_data_client import fetch_team_matches
from rugby_sim.engine.match_engine import MatchEngine
from rugby_sim.tournament.real_fixtures import load_real_club_fixtures, split_regular_season_and_playoffs

LEAGUE_KEY = "premiership"
SEASON = "2024"
RUNS_PER_FIXTURE = 21  # matches calibrate_ratings.py's raised seed count


def _real_scores_by_match_id() -> dict:
    """`{match_id: (home_name, home_score, away_name, away_score)}` for
    every real club in `CLUBS_BY_CODE`, built from each club's own
    `fetch_team_matches` log (home/away isn't tagged there - resolved by
    whichever side's row this came from, "team" vs "team_vs")."""
    by_match: dict = {}
    for code, entry in CLUBS_BY_CODE.items():
        df = fetch_team_matches(entry.dataset_team_id)
        if df is None or df.empty:
            continue
        rows = df.dropna(subset=["score", "team_vs_score", "match_id"])
        for _, row in rows.iterrows():
            mid = row["match_id"]
            if mid in by_match:
                continue  # already captured from the opponent's own log
            by_match[mid] = (entry.name, float(row["score"]), row["team_vs"], float(row["team_vs_score"]))
    return by_match


def real_winner(home_score: float, away_score: float, home: str, away: str) -> str:
    if home_score == away_score:
        return "draw"
    return home if home_score > away_score else away


def main() -> None:
    print(f"Loading real {LEAGUE_KEY} {SEASON} regular-season fixtures...")
    fixtures = load_real_club_fixtures(LEAGUE_KEY, SEASON)
    regular, _playoffs = split_regular_season_and_playoffs(fixtures)
    print(f"{len(regular)} regular-season fixtures.")

    print("Building real score lookup from club match logs...")
    scores = _real_scores_by_match_id()

    print("Building squads for every club in this league from real rugbydata stats...")
    club_names = sorted({f.home for f in regular} | {f.away for f in regular})
    code_by_name = {entry.name: code for code, entry in CLUBS_BY_CODE.items()}
    teams = {}
    for name in club_names:
        code = code_by_name[name]
        pool = build_club_pool(code)
        teams[name] = auto_draft_team(name, pool)

    evaluable = [fx for fx in regular if fx.match_id in scores]
    print(f"{len(evaluable)}/{len(regular)} fixtures have a real score on record.\n")

    for condition, use_signal in (("WITHOUT combined signal (squad only)", False), ("WITH combined signal", True)):
        modal_correct = 0
        win_rate_sum = 0.0
        for fx in evaluable:
            _h, hs, _a, as_ = scores[fx.match_id]
            actual = real_winner(hs, as_, fx.home, fx.away)
            legacy = None
            if use_signal:
                legacy = {
                    fx.home: club_legacy_rating(code_by_name[fx.home], teams[fx.home]),
                    fx.away: club_legacy_rating(code_by_name[fx.away], teams[fx.away]),
                }
            outcomes = Counter()
            for run_i in range(RUNS_PER_FIXTURE):
                seed = hash((fx.home, fx.away, run_i, use_signal)) & 0xFFFFFFFF
                result = MatchEngine(
                    teams[fx.home], teams[fx.away], seed=seed, team_legacy_rating=legacy,
                ).run()
                w = result.winner
                outcomes[w.name if w else "draw"] += 1
            predicted, _votes = outcomes.most_common(1)[0]
            modal_correct += predicted == actual
            win_rate_sum += outcomes.get(actual, 0) / RUNS_PER_FIXTURE
        n = len(evaluable) or 1
        mc_accuracy = 100 * win_rate_sum / n
        modal_pct = 100 * modal_correct / n
        print(f"{condition}:")
        print(f"  Monte Carlo win-rate accuracy (headline): {mc_accuracy:.1f}%")
        print(f"  Modal-vote accuracy (legacy): {modal_correct}/{len(evaluable)} ({modal_pct:.1f}%)")

    print(
        "\nDirectional sanity check only, not a predictive-accuracy claim - "
        "real club rugby has upsets a box-score-derived heuristic model "
        "cannot and should not try to fully reproduce."
    )


if __name__ == "__main__":
    main()
