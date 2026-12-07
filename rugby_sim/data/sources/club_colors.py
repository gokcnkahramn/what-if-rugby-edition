"""Real primary home-jersey color per domestic club, for the pitch-diagram
visualization - the club equivalent of `team_colors.py`. Unlike that
module (hand-researched via WebSearch), every value below was parsed
PROGRAMMATICALLY from each club's own Wikipedia infobox kit-color fields
(`{{Infobox rugby team}}`'s `| body1 = <hex>` - the home jersey's torso
color - with a documented fallback chain for the handful of pages that
leave `body1` blank: `leftarm1`, then `body2`, then `socks1`, then a small
named-color table for the rare page that spells it "white"/"black" instead
of a hex code), via a one-off discovery script, then committed here -
same "curated, real, committed to the repo" convention `team_colors.py`
documents, just automated instead of manually researched since club kit
colors ARE a structured infobox field (unlike `team_colors.py`'s unions,
whose own infobox has no equivalent field).

3 of the 51 registered clubs (BAY/Aviron Bayonnais, CHI/Chiefs, HUR/
Hurricanes) have no usable hex or named value in ANY of the fields this
script checked - their own Wikipedia infobox leaves every kit-color field
blank - so they are honestly left OUT of this dict rather than guessed;
the frontend's existing "no known color" fallback applies to them, same
as any union missing from `TEAM_COLORS`.
"""

from __future__ import annotations

#: Club code (see `club_registry.CLUB_REGISTRY`) -> real primary home
#: jersey hex color.
CLUB_COLORS = {
    "BAT": "#0033CC",
    "BEN": "#01915C",
    "BLU": "#0000CC",
    "BRI": "#000066",
    "BRU": "#FFFFFF",
    "BUL": "#75C2EE",
    "CAS": "#FFFFFF",
    "CDF": "#71C8F3",
    "CLE": "#FFF000",
    "CON": "#00492C",
    "CRU": "#FF0000",
    "DRA": "#FFD700",
    "DRU": "#0A14BE",
    "EDI": "#000055",
    "EXE": "#000000",
    "FOR": "#0000CC",
    "GLA": "#000000",
    "GLO": "#CC0000",
    "HAR": "#CD273D",
    "HIG": "#003060",
    "LEI": "#044231",
    "LEN": "#0000FF",
    "LIO": "#FF0000",
    "LYO": "#1F1B1C",
    "MOA": "#29D0DD",
    "MON": "#0B1838",
    "MTB": "#3A9057",
    "MUN": "#D50032",
    "NEW": "#000000",
    "NOR": "#008469",
    "OSP": "#000000",
    "PAU": "#004231",
    "PER": "#94D4EF",
    "RAC": "#FFFFFF",
    "RED": "#62003D",
    "ROC": "#000000",
    "SAL": "#000099",
    "SAR": "#000000",
    "SCA": "#CB1B1B",
    "SFP": "#FE84C2",
    "SHA": "#444444",
    "STO": "#FFFFFF",
    "TLN": "#EB2D3A",
    "TLS": "#000000",
    "UBB": "#FFFFFF",
    "ULS": "#FCFCFC",
    "WAR": "#86D1FD",
    "ZEB": "#FFFF00",
}
