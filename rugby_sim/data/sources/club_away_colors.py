"""Real away-jersey base color for the handful of clubs whose away kit is a
genuinely different solid color from their home kit (`club_colors.py`), not
just the same base with a pattern accent on top (`club_kit_patterns.py`).

Every other club/union in the game has no entry here and keeps the existing,
original behavior untouched: its away side renders in the SAME base color as
its home side (`CLUB_COLORS`/`TEAM_COLORS`), with `club_kit_patterns.py`'s
`away` pattern (if any) layered on top of that same base - this is still
correct for the vast majority of real kits, where the away jersey is just an
accent/trim change rather than a different base color entirely.

This file exists because Pro D2, Currie Cup, and Japan Rugby League One were
added to the game after `club_colors.py`'s original infobox-scraping pass,
so none of their clubs had ANY color data (home or away) until the user
hand-supplied a real home/away hex pair for every one of them - see
`club_colors.py`'s own "Pro D2, Currie Cup, Japan Rugby League One" section
for the home half of this same data.

Clubs tracked twice under separate registry codes for the same real
jersey (Oyonnax/Brive/Vannes/US Montauban's Top14+Pro D2 dual entries, see
`club_registry.py`) only have an away color recorded here under their Pro D2
code - the Top 14 code side of these clubs (OYO/BRI.../VAN/UBB) predates this
file and never had its own away color surveyed, so it still falls back to
the single-base behavior described above until/unless that gets filled in
too.
"""

from __future__ import annotations

#: Club code (see `club_registry.CLUB_REGISTRY`) -> real away-jersey hex
#: color. Only present for clubs whose away kit is a genuinely different
#: solid base color, not merely a `duz`/pattern accent on the home base.
CLUB_AWAY_COLORS = {
    # -- Pro D2 --
    "BIA": "#FFFFFF", "AGN": "#FFFFFF", "AUR": "#003A70", "BEZ": "#0033A0",
    "CAR": "#111111", "COL": "#FFFFFF", "DAX": "#FFFFFF", "GRE": "#D50032",
    "MDM": "#111111", "NIC": "#111111", "PRV": "#FFFFFF", "SOY": "#FFFFFF",
    "NEV": "#FFD100", "VAR": "#FFFFFF", "OYP": "#E30613", "BRP": "#FFFFFF",
    "VNP": "#FFFFFF", "MTP": "#111111",

    # -- Currie Cup --
    "CHE": "#FFFFFF", "VBU": "#8FD3F4", "GLI": "#FFFFFF", "GRQ": "#FFFFFF",
    "PUM": "#111111", "SHX": "#FFFFFF", "WPR": "#FFFFFF", "GRF": "#F36F21",
    "KAV": "#FFD100",

    # -- Japan Rugby League One --
    "BRT": "#FFFFFF", "HKL": "#003366", "KKS": "#FFFFFF", "KUB": "#FFFFFF",
    "MHH": "#FFFFFF", "MSD": "#FFFFFF", "SWK": "#FFFFFF", "SBR": "#FFFFFF",
    "TSG": "#111111", "TBL": "#FFFFFF", "TYV": "#111111", "YCE": "#FFFFFF",
    "URD": "#E30613", "GRT": "#FFFFFF",
}
