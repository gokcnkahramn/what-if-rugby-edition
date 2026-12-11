## Calibration and rating sanity checks

Three re-runnable scripts keep the rating pipeline honest. None is chased
to a perfect score - real rugby has upsets on purpose; they exist to catch
regressions when the model changes, and every number below is reported
as-measured, never tuned/cherry-picked to look better.

**Metric: Monte Carlo win-rate accuracy.** Each real fixture is simulated
many times with different seeds (the engine is randomized, so a single run
is noise). Instead of only checking whether the *modal* (most common)
simulated winner matches the real winner, the headline number is the mean,
across all fixtures, of the fraction of runs that actually backed the real
winner - i.e. the model's own implied win-probability for the side that
really won. A modal-vote accuracy is still printed alongside it for
continuity, but the Monte Carlo win-rate is the number to read.

### Team-strength signal

`MatchEngine.team_legacy_rating` blends each side's real-world strength
into the match engine's edge calculation:

- **National teams** (`rankings.blended_national_rating`): a hand-entered,
  dated snapshot of World Rugby ranking points (`WR_RANKING_SEED`) blended
  with this match's own real squad quality (`Lineup.squad_quality_score()`,
  derived from real rugbydata box-score stats):

  ```
  rating = ranking_points * 0.65 + squad_quality * 0.35
  ```

- **Club teams** (`club_strength.club_legacy_rating`): clubs have no
  official world ranking, so this blends three real, derivable signals
  instead:

  ```
  rating = squad_quality * 0.5 + pct_capped_internationals * 0.2 + european_cup_rating * 0.3
  ```

  - `squad_quality` - same `Lineup.squad_quality_score()` as above.
  - `pct_capped_internationals` - share of a club's starting XV who are a
    real, currently-capped international (name-matched against every
    union's own Wikipedia "Current squad" listing).
  - `european_cup_rating` - real win rate in the Champions Cup / Challenge
    Cup since 2022, rescaled onto the same band as `WR_RANKING_SEED`. Clubs
    with no real rows here (all of Super Rugby Pacific, and any club never
    featured in these cups) honestly renormalize onto just the other two
    signals (`0.5/0.2` -> `0.71/0.29`) rather than inventing a number.

Both are a bounded edge hook (`TEAM_LEGACY_MAX_BONUS`, +/-0.12), so a side's
real-world strength nudges the simulation rather than deciding it outright.

### Real, measured results

- **`scripts/calibrate_ratings.py`** - real 2024 Six Nations, 15 fixtures,
  21 seeded runs each:

  | | Without combined signal | With combined signal |
  |---|---|---|
  | Monte Carlo win-rate accuracy | 47.6% | **54.0%** |
  | Modal-vote accuracy | 8/15 (53%) | 9/15 (60%) |

- **`scripts/calibrate_club_ratings.py`** - real 2024 Premiership, 90
  regular-season fixtures, 21 seeded runs each:

  | | Without combined signal | With combined signal |
  |---|---|---|
  | Monte Carlo win-rate accuracy | 50.1% | 50.2% |
  | Modal-vote accuracy | 46/90 (51.1%) | 46/90 (51.1%) |

- **`calibrate_ratings_out_of_sample.py`** reruns the Six Nations set with a
  leakage-free prior-season roster (no real match outcome being predicted
  contributed to the ratings used to predict it).
- **`scripts/calibrate_ratings_broad.py`** runs the same Monte Carlo
  win-rate metric against all 90 real fixtures in this project's Classic
  Matches catalog (1995-2026, Rugby World Cup / Six Nations / Rugby
  Championship), 25 seeded runs each, including the engine's real
  `home_advantage` flag for any fixture genuinely played at the home side's
  own venue.

**Reading these numbers honestly:** the combined signal is a real,
measurable improvement for national teams under this metric, and neutral
(not a regression) for clubs - the Champions Cup/Challenge Cup component
currently has little room to move club matches, since most Premiership
fixtures are between two clubs that both have that data (so the signal is
present on both sides and partially cancels) or involve the `TEAM_LEGACY_MAX_BONUS`
bound limiting how far any single signal can swing the engine's edge.
