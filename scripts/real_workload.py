"""What each position does in a real match: prints the table of
`rugby_sim/engine/rules/workload.py`, worked out from the Six Nations matches
in the project's own data cache (the same ones `realism.py` measures against).

    python scripts/real_workload.py

The data names positions coarsely ("prop", "flanker") and has a row for every
player of the 23, without his minutes. So the work of a position is added up
over everybody listed there and divided by its shirts: a starter and whoever
replaces him share one shirt for 80 minutes.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from realism import _real_rows  # noqa: E402  (also makes `rugby_sim` importable)

COLUMNS = {
    "tackles_made": "tackles_made", "tackles_missed": "tackles_missed", "carries": "carries",
    "metres_gained": "metres_carried", "defenders_beaten": "defenders_beaten", "passes": "passes",
    "kicks": "kicks_from_hand", "knock_ons": "turnover_knock_on", "penalties_conceded": "penalties_conceded",
    "turnovers_won": "turnovers_won", "tries": "tries",
}
# Labels that are used for one another in the data are counted together and
# shared out by what a player of each label does per match.
SHIRTS = (
    {"prop": 2}, {"hooker": 1}, {"lock": 2}, {"flanker": 2, "back_row": 1},
    {"scrum_half": 1}, {"fly_half": 1}, {"centre": 2}, {"wing": 2, "fullback": 1},
)


def workload() -> dict:
    """{label: {statistic: per shirt and match}}"""
    rows = _real_rows()
    found: dict = {}
    for statistic, column in COLUMNS.items():
        known = rows[rows[column].notna()]
        sides = known.groupby(["match_id", "team"]).ngroups
        for shirts in SHIRTS:
            group = known[known["position"].isin(shirts)]
            per_player = group.groupby("position")[column].mean()
            unit = group[column].sum() / sides / sum(per_player[label] * count for label, count in shirts.items())
            for label in shirts:
                found.setdefault(label, {})[statistic] = float(per_player[label] * unit)
    return found


def main() -> None:
    table = workload()
    print(f"{'':12s}" + "".join(f"{name:>20s}" for name in COLUMNS))
    for label, statistics in table.items():
        print(f"{label:12s}" + "".join(f"{statistics[name]:20.2f}" for name in COLUMNS))


if __name__ == "__main__":
    main()
