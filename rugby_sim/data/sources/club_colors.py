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

The pages of Aviron Bayonnais, the Chiefs and the Hurricanes name no colour
in any of these fields, only a drawing of the shirt (`pattern_b1`, a file
`Kit body <name>.png` on Wikimedia Commons). Theirs is the main colour of that
drawing, or of the shirt the Italian page describes (Hurricanes 2023).

On five more pages `body1` is only the white under such a drawing, which hides
it: the Brumbies, Castres, Racing 92, the Stormers and Bordeaux Begles. They
have the colour of the drawing as well, and with it the patterns of
`club_kit_patterns.py` show.
"""

from __future__ import annotations

#: Club code (see `club_registry.CLUB_REGISTRY`) -> real primary home
#: jersey hex color.
CLUB_COLORS = {
    "BAT": "#0033CC",
    "BEN": "#01915C",
    "BLU": "#0000CC",
    "BRI": "#000066",
    "BRU": "#222442",
    "BUL": "#75C2EE",
    "CAS": "#3574C2",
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
    "RAC": "#AED3F4",
    "RED": "#62003D",
    "ROC": "#000000",
    "SAL": "#000099",
    "SAR": "#000000",
    "SCA": "#CB1B1B",
    "SFP": "#FE84C2",
    "SHA": "#444444",
    "STO": "#313AB5",
    "TLN": "#EB2D3A",
    "TLS": "#000000",
    "UBB": "#632B34",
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

    # -- Read from a drawing of the shirt, see above. Black Lion: from its page
    # on the French Wikipedia. --
    "BAY": "#8DBEE0", "CHF": "#000000", "HUR": "#FEDE00", "BLL": "#1C191C",

    # -- The Top 14 years of clubs that are OYP, BRP and VNP in the Pro D2: the same shirts. --
    "OYO": "#111111", "BRV": "#111111", "VAN": "#002B49",
}
