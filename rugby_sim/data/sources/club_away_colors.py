"""The away shirt of every club: the colour of the cloth. What is on it is in `club_kit_patterns.py`.

Where they are from:

- Pro D2, Currie Cup and Japan Rugby League One: given by hand, together with the home
  shirts of these clubs (see that part of `club_colors.py`).
- The others: the kits in the infoboxes of Wikipedia, as they were on 1 January 2027, with
  the drawings that lie over them (`Kit body ...` on Wikimedia Commons). The English page,
  unless another one is named. Where the drawing hides the cloth, this is its main colour.

A club that is in the game twice, in the Top 14 and in Pro D2 (see `club_list.py`), wears
the same under both codes.
"""

from __future__ import annotations

#: Code of a club (see `club_registry.py`) -> colour of its away shirt.
CLUB_AWAY_COLORS = {
    # -- Premiership --
    "BAT": "#FFFFFF", "BRI": "#85E9FF", "EXE": "#FFFFFF", "GLO": "#FFE4FC", "HAR": "#B5ECFA",
    "LEI": "#C4C6FB", "NEW": "#FFFFFF", "NOR": "#DEF6F7", "SAL": "#FFFFFF", "SAR": "#FFFFFF",
    "WAS": "#FFFFFF",  # French and German page, the English one has a later shirt
    "WOR": "#FFFFFF",  # until 2022, as its pattern says
    "LIR": "#FFFFFF",

    # -- Top 14 --
    "BAY": "#1C2638", "CAS": "#FFFFFF", "CLE": "#0A365A", "LYO": "#6F0F20", "MON": "#E7EDF3",
    "PAU": "#FFFFFF", "PER": "#FED831", "RAC": "#171A26", "ROC": "#FFFFFF", "SFP": "#000080",
    "TLN": "#FFFFFF", "TLS": "#FFFFFF", "UBB": "#FFFFFF",
    "OYO": "#E30613", "BRV": "#FFFFFF", "VAN": "#FFFFFF", "MTB": "#111111",  # OYP, BRP, VNP and MTP below

    # -- United Rugby Championship --
    "BEN": "#73347A", "BUL": "#E6F7FF", "CDF": "#FFFFFF", "CON": "#B3D9CD", "DRA": "#444444",
    "EDI": "#FF5F1F", "GLA": "#7AE1FF", "LEN": "#D4D4D6", "LNS": "#444444", "MUN": "#FFFFFF",
    "OSP": "#FFFFFF", "SCA": "#FFFFFF", "SHA": "#FFFFFF", "STO": "#000000",
    "ULS": "#000080",  # French page; the club calls it "the return of navy" in 2026
    "ZEB": "#FFFFFF",  # French page, the English one has a yellow shirt like its own here

    # -- Super Rugby --
    "BLU": "#FFFFFF", "CHF": "#FFFFFF", "CRU": "#FFFFFF", "DRU": "#FFFFFF", "FOR": "#FFCC00",
    "HIG": "#AF172E", "HUR": "#C0C0C0", "MOA": "#FFFFFF", "REB": "#FF0000", "RED": "#FFFFFF",
    "WAR": "#FFFFFF",
    "BRU": "#FFFFFF",  # the cloth and its sleeves, the drawing on it is that of an older, navy one

    # -- Black Lion, from Georgia --
    "BLL": "#F5FAFE",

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
