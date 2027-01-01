"""The second shirt of every country, which it puts on when its own looks too much like
that of its hosts (`web/js/components/kit.js` decides that).

From the kits in the infoboxes of Wikipedia, as they were on 1 January 2027: the English
page, or another language where that is said. An infobox names the colour of the cloth and
often a drawing that lies over it (`Kit body ...` on Wikimedia Commons). Where the drawing
hides the cloth, this is the main colour of the drawing.

The Barbarians, the Lions and the Pacific Islanders brought only one shirt to their
matches, so they aren't here and their opponents change.
"""

from __future__ import annotations

#: Code of a country -> colour of its second shirt. What is on it is in `team_kit_patterns.py`.
TEAM_AWAY_COLORS = {
    "ENG": "#3A2C68",
    "FRA": "#FFFFFF",
    "IRE": "#FFFFFF",
    "SCO": "#E0ABF7",
    "WAL": "#FFFFFF",
    "ITA": "#E2E2E2",
    "NZL": "#FFFFFF",
    "AUS": "#FFFFFF",
    "RSA": "#FFFFFF",
    "ARG": "#163459",
    "JPN": "#1C0D6F",
    "FIJ": "#62B5E5",
    "GEO": "#FFFFFF",
    "ROU": "#F0EFEB",
    "ESP": "#0E1B5F",
    "POR": "#FFFFFF",
    "SAM": "#FFFFFF",
    "TGA": "#FFFFFF",
    "USA": "#002955",
    "CAN": "#FFFFFF",
    "URU": "#FEC352",
    "CHI": "#001A80",
    "NAM": "#FFFFFF",
    "SUI": "#FFFFFF",
    "GER": "#FFFFFF",
    "POL": "#DC143C",  # Italian page; what it wears at home there, for here it is white at home
    "NED": "#004080",
    "BEL": "#FCE242",
    "RUS": "#253362",
    "HKG": "#19395F",  # Italian page; what it wears at home there, for here it is red at home
    "ZIM": "#FFFFFF",  # no page has a second shirt that isn't green too: the other colour of its hoops
}
