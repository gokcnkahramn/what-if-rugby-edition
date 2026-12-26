"""Real home/away jersey PATTERNS for national/invitational sides - the
union-level twin of `club_kit_patterns.py` (read that module's own
docstring for the shared pattern-type vocabulary and data-shape
conventions; both are keyed and merged into the frontend the same way
`team_colors.py`/`club_colors.py` already are).

Keys match `union_registry.UNION_REGISTRY`'s codes, plus "BAR"/"LIO"/"PAC"
(Barbarians/British & Irish Lions/Pacific Islanders - same invitational-
side convention `team_colors.py` already documents). Pacific Islanders gets
a `duz` entry with empty accent colors despite `team_colors.py` itself
having no color entry for them at all (see that module's own docstring on
why - genuinely inconsistent historical kit colors) - there is nothing
dishonest about recording "no pattern" for a side with no established color
either, so it's kept here for completeness rather than omitted.
"""

from __future__ import annotations

from .club_kit_patterns import KitPattern, _duz

TEAM_KIT_PATTERNS: dict[str, KitPattern] = {
    # -- Tier 1 --
    "ENG": {"home": _duz(), "away": _duz()},
    "FRA": {"home": _duz(), "away": _duz()},
    "IRE": {"home": _duz(), "away": _duz()},
    "SCO": {"home": {"type": "yan_panel", "colors": ["#003B70", "#007A3D"]}, "away": _duz()},
    "WAL": {"home": _duz(), "away": _duz()},
    "ITA": {"home": _duz(), "away": _duz()},
    "NZL": {"home": _duz(), "away": _duz()},
    "AUS": {"home": _duz(), "away": _duz()},
    "RSA": {"home": _duz(), "away": _duz()},
    "ARG": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "JPN": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "FIJ": {"home": {"type": "yan_panel", "colors": ["#1C1C1C"]}, "away": _duz()},

    # -- Tier 2 --
    "GEO": {"home": _duz(), "away": _duz()},
    "ROU": {"home": _duz(), "away": _duz()},
    "ESP": {"home": _duz(), "away": _duz()},
    "POR": {"home": _duz(), "away": _duz()},
    "SAM": {"home": _duz(), "away": _duz()},
    "TGA": {"home": _duz(), "away": _duz()},
    "USA": {"home": _duz(), "away": {"type": "capraz_bant", "colors": ["#BF0D3E", "#FFFFFF"]}},
    "CAN": {"home": _duz(), "away": _duz()},
    "URU": {"home": _duz(), "away": _duz()},
    "CHI": {"home": _duz(), "away": _duz()},
    "NAM": {"home": _duz(), "away": _duz()},

    # -- Wiki-only / light coverage --
    "SUI": {"home": _duz(), "away": _duz()},
    "GER": {"home": _duz(), "away": _duz()},
    "POL": {"home": _duz(), "away": _duz()},
    "NED": {"home": _duz(), "away": _duz()},
    "BEL": {"home": _duz(), "away": _duz()},
    "RUS": {"home": _duz(), "away": _duz()},
    "HKG": {"home": _duz(), "away": _duz()},
    "ZIM": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},

    # -- Composite/invitational --
    "LIO": {"home": _duz(), "away": {"type": "capraz_bant", "colors": ["#B22234"]}},
    "BAR": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": {"type": "yatay_cizgi", "colors": ["#1C1C1C"]}},
    "PAC": {"home": _duz(), "away": _duz()},
}
