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

3 of the 51 registered clubs (BAY/Aviron Bayonnais, CHF/Chiefs, HUR/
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
    "LNS": "#FF0000",  # Lions (URC) - code "LNS", not "LIO" (that's the B&I Lions' own code)
    "LYO": "#1F1B1C",
    "MOA": "#29D0DD",
    "MON": "#0B1838",
    "MTB": "#3A9057",
    "MUN": "#D50032",
    "NEW": "#000000",
    # Nice (Pro D2, code "NIC") - hand-added per the user's own description
    # of the real kit (thick red/black vertical stripes), not parsed from
    # a Wikipedia infobox like the rest of this file.
    "NIC": "#C8102E",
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

    # -- Pro D2, Currie Cup, Japan Rugby League One (added later - these 3
    # leagues were never covered by the original infobox-scraping script
    # above, so none of their clubs had a color at all until the user
    # hand-supplied real home/away hex pairs for every one of them; see
    # `club_away_colors.py` for the matching away-kit half of this data). --
    "BIA": "#E30613", "AGN": "#00338D", "AUR": "#D50032", "BEZ": "#C8102E",
    "CAR": "#FFD100", "COL": "#003893", "DAX": "#D50032", "GRE": "#0033A0",
    "MDM": "#FFD100", "PRV": "#111111", "SOY": "#5C2D91", "NEV": "#002F6C",
    "VAR": "#111111", "OYP": "#111111", "BRP": "#111111", "VNP": "#002B49",
    "MTP": "#006838",

    "CHE": "#F36F21", "VBU": "#0033A0", "GLI": "#D50032", "GRQ": "#0072CE",
    "PUM": "#E31837", "SHX": "#111111", "WPR": "#002D72", "GRF": "#582C83",
    "KAV": "#111111",

    "BRT": "#111111", "HKL": "#7A1C3D", "KKS": "#D50032", "KUB": "#F36F21",
    "MHH": "#CC0000", "MSD": "#006A4E", "SWK": "#0033A0", "SBR": "#005BAC",
    "TSG": "#FFD100", "TBL": "#C8102E", "TYV": "#006633", "YCE": "#BA0C2F",
    "URD": "#001E62", "GRT": "#007A33",

    # -- 4 historical/defunct clubs (Wasps RFC, Worcester Warriors, London
    # Irish all left the Premiership after 2022-23; Melbourne Rebels was
    # axed from Super Rugby Pacific after 2024) - never covered by the
    # original infobox-scraping pass above (a defunct club's Wikipedia page
    # often drops its infobox kit-color fields entirely), so like the Pro D2/
    # Currie Cup/JRLO block above, these were missing their base color
    # entirely until hand-added from the user's own real-kit notes. --
    "WAS": "#1C1C1C", "WOR": "#0B1838", "LIR": "#00592C", "REB": "#0B1838",
}
