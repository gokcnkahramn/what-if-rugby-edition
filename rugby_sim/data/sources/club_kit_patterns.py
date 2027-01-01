"""Real home/away jersey PATTERNS (stripes, hoops, halves, quarters, accent
bands, checks, motifs) layered on top of the solid base color already in
`club_colors.py` - same "curated, real" convention as that module, just
hand-supplied by the user (who cross-checked each club's own real kit
photos) rather than parsed from a Wikipedia infobox field, since a kit
pattern isn't a structured infobox field the way a single color is.

Pattern type vocabulary (Turkish, as given by the user - kept verbatim as
the canonical identifiers, since the frontend pattern renderer keys off
these same strings directly rather than translating them):
    duz           - solid single color (default/no pattern, most clubs)
    yatay_cizgi   - horizontal stripes/hoops
    dikey_cizgi   - vertical stripes
    kareli        - checkered/check
    yarim         - halves (two colors split down the middle)
    ceyrek        - quarters (four-color quadrants)
    v_yaka_bant   - V-neck/collar accent band
    capraz_bant   - diagonal/cross sash band
    yan_panel     - side/shoulder accent panel
    gogus_bandi   - band across the chest, of one color or of two
    omuz          - shoulders and top of the chest in another color
    desenli       - decorative motif (tribal/national design) - the
                    frontend renders this as an abstract dot/overlay
                    pattern, not a literal motif (not practical to draw
                    faithfully at jersey-icon scale)

Each entry: {"home": {"type": <str>, "colors": [hex, ...]}, "away": {...}}.
`colors` is the pattern's OWN accent color(s) on top of the shirt's:
`CLUB_COLORS[code]` at home, `CLUB_AWAY_COLORS[code]` away. `duz` entries
always carry an empty `colors` list (no accent needed) but are still present
explicitly for every club, never omitted, so a lookup miss unambiguously
means "no kit pattern data recorded at all" rather than "confirmed plain."

Six away shirts that had been noted as plain follow the drawing their color
is from (see `club_away_colors.py`): those of Edinburgh, the Dragons, the
Lions, the Scarlets, the Sharks and Toulouse.

A handful of historical clubs (Wasps/Worcester/London Irish/Melbourne
Rebels) have no single-pattern kit in the user's own notes, just loose
multi-era color detail - recorded as `duz` with those colors kept as the
accent list for a closer swatch, same honest-approximation spirit as
`desenli` above.

Clubs tracked twice under different registry codes for the same real
jersey (Oyonnax/Brive/Vannes/US Montauban's Top14+Pro D2 dual entries - see
`club_list.py`) get one identical entry per code - same
real kit, just two internal codes. `NIC` (Nice, Pro D2) was filled in after
the fact from the user's own follow-up description of the real kit (see its
entry below for the approximation this required).
"""

from __future__ import annotations

from typing import Dict, List, TypedDict


class KitSide(TypedDict):
    type: str
    colors: List[str]


class KitPattern(TypedDict):
    home: KitSide
    away: KitSide


def _duz(colors: List[str] = ()) -> KitSide:
    return {"type": "duz", "colors": list(colors)}


CLUB_KIT_PATTERNS: Dict[str, KitPattern] = {
    # -- Premiership Rugby --
    "BAT": {"home": {"type": "yatay_cizgi", "colors": ["#1C1C1C", "#FFFFFF"]}, "away": _duz()},
    "BRI": {"home": _duz(), "away": _duz()},
    "EXE": {"home": _duz(), "away": _duz()},
    "GLO": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "HAR": {
        "home": {"type": "ceyrek", "colors": ["#00A3E0", "#8A1538", "#007A3D", "#5C3D2E", "#8C9296"]},
        "away": {"type": "v_yaka_bant", "colors": ["#00A3E0", "#8A1538", "#007A3D", "#1C1C1C"]},
    },
    "LEI": {"home": {"type": "yatay_cizgi", "colors": ["#D21034", "#FFFFFF"]}, "away": _duz()},
    "NEW": {"home": _duz(), "away": _duz()},
    "NOR": {"home": {"type": "yatay_cizgi", "colors": ["#1C1C1C", "#FFB81C"]}, "away": _duz()},
    "SAL": {"home": _duz(), "away": _duz()},
    "SAR": {"home": _duz(), "away": _duz()},
    # -- Premiership: historical/defunct (see club_registry.py) --
    "WAS": {"home": _duz(["#FFB81C"]), "away": _duz(["#FFFFFF"])},
    "WOR": {"home": _duz(["#FFB81C", "#0072CE"]), "away": _duz(["#FFFFFF"])},
    "LIR": {"home": _duz(["#FFFFFF"]), "away": _duz(["#007A3D"])},

    # -- Top 14 --
    "BAY": {"home": _duz(), "away": _duz()},
    "UBB": {"home": {"type": "v_yaka_bant", "colors": ["#FFFFFF"]}, "away": {"type": "v_yaka_bant", "colors": ["#6F1D2C"]}},
    "CAS": {"home": _duz(), "away": {"type": "capraz_bant", "colors": ["#0055A4"]}},
    "CLE": {"home": {"type": "yan_panel", "colors": ["#002654"]}, "away": _duz()},
    "ROC": {"home": _duz(), "away": _duz()},
    "LYO": {"home": _duz(), "away": _duz()},
    "MON": {"home": _duz(), "away": _duz()},
    "PAU": {"home": {"type": "yarim", "colors": ["#FFFFFF"]}, "away": _duz()},
    "PER": {"home": _duz(), "away": {"type": "dikey_cizgi", "colors": ["#DA121A"]}},
    "RAC": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "SFP": {"home": {"type": "desenli", "colors": ["#002654"]}, "away": {"type": "desenli", "colors": ["#EC0677"]}},
    "TLN": {"home": _duz(), "away": _duz()},
    "TLS": {"home": _duz(), "away": {"type": "gogus_bandi", "colors": ["#FF0000", "#000000"]}},
    "MTB": {"home": _duz(), "away": _duz()},
    # -- Top 14: historical/relegated (see club_registry.py) --
    "BRV": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "OYO": {"home": _duz(), "away": _duz()},
    "VAN": {"home": _duz(), "away": _duz()},
    # -- Pro D2's 2nd ClubEntry for the same yo-yo clubs above (same real kit) --
    "BRP": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "OYP": {"home": _duz(), "away": _duz()},
    "VNP": {"home": _duz(), "away": _duz()},
    "MTP": {"home": _duz(), "away": _duz()},

    # -- United Rugby Championship --
    "BEN": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "BUL": {"home": _duz(), "away": {"type": "desenli", "colors": ["#EC0677"]}},
    "CDF": {"home": {"type": "yatay_cizgi", "colors": ["#1C1C1C"]}, "away": _duz()},
    "CON": {"home": _duz(), "away": _duz()},
    "DRA": {"home": _duz(), "away": {"type": "kareli", "colors": ["#000000"]}},
    "EDI": {"home": _duz(), "away": {"type": "yatay_cizgi", "colors": ["#000055"]}},
    "GLA": {"home": _duz(), "away": _duz()},
    "LEN": {"home": _duz(), "away": _duz()},
    "LNS": {"home": _duz(), "away": {"type": "yatay_cizgi", "colors": ["#000000"]}},
    "MUN": {"home": _duz(), "away": _duz()},
    "OSP": {"home": _duz(), "away": _duz()},
    "SCA": {"home": _duz(), "away": {"type": "omuz", "colors": ["#000099"]}},
    "SHA": {"home": _duz(), "away": {"type": "yatay_cizgi", "colors": ["#F4B5B8"]}},  # thin red lines
    "STO": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "ULS": {"home": _duz(), "away": _duz()},
    "ZEB": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF", "#E4002B", "#00A859", "#0072CE"]}, "away": _duz()},

    # -- Super Rugby Pacific --
    "BRU": {"home": {"type": "yan_panel", "colors": ["#FFFFFF", "#FFB81C"]}, "away": _duz()},
    "FOR": {"home": _duz(), "away": _duz()},
    "RED": {"home": _duz(), "away": _duz()},
    "WAR": {"home": _duz(), "away": _duz()},
    "DRU": {"home": {"type": "desenli", "colors": ["#FFFFFF", "#1C1C1C"]}, "away": {"type": "desenli", "colors": ["#009CDE", "#1C1C1C"]}},
    "BLU": {"home": _duz(), "away": _duz()},
    "CHF": {"home": {"type": "desenli", "colors": ["#D21034", "#FFB81C"]}, "away": {"type": "desenli", "colors": ["#1C1C1C", "#D21034"]}},
    "CRU": {"home": _duz(), "away": _duz()},
    "HIG": {"home": _duz(), "away": _duz()},
    "HUR": {"home": _duz(), "away": _duz()},
    "MOA": {"home": {"type": "desenli", "colors": ["#002654"]}, "away": {"type": "desenli", "colors": ["#0085AD"]}},
    # -- Super Rugby Pacific: historical/axed (see club_registry.py) --
    "REB": {"home": _duz(["#D21034", "#FFFFFF"]), "away": _duz(["#009CDE"])},

    # -- Pro D2 (France, 2nd tier) --
    "BIA": {"home": {"type": "yarim", "colors": ["#FFFFFF"]}, "away": _duz()},
    "AGN": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "AUR": {"home": _duz(), "away": _duz()},
    "BEZ": {"home": _duz(), "away": _duz()},
    "CAR": {"home": _duz(), "away": _duz()},
    "COL": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "DAX": {"home": _duz(), "away": _duz()},
    "GRE": {"home": _duz(), "away": _duz()},
    "MDM": {"home": _duz(), "away": _duz()},
    "PRV": {"home": _duz(), "away": _duz()},
    "SOY": {"home": _duz(), "away": _duz()},
    "NEV": {"home": _duz(), "away": _duz()},
    "VAR": {"home": {"type": "kareli", "colors": ["#FFFFFF"]}, "away": _duz()},
    # Nice: classic home kit is thick red/black vertical stripes (base color
    # in `club_colors.py` is the red, black is this pattern's own accent).
    # Away kit is a plain black base (now a real distinct base color via
    # `club_away_colors.py`, not an accent on the home base), so no pattern
    # accent is needed here.
    "NIC": {"home": {"type": "dikey_cizgi", "colors": ["#1C1C1C"]}, "away": _duz()},

    # -- Currie Cup (South Africa) --
    "CHE": {"home": _duz(), "away": _duz()},
    "VBU": {"home": _duz(), "away": _duz()},
    "GLI": {"home": _duz(), "away": _duz()},
    "GRQ": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "PUM": {"home": _duz(), "away": _duz()},
    "SHX": {"home": _duz(), "away": _duz()},
    "WPR": {"home": {"type": "yatay_cizgi", "colors": ["#FFFFFF"]}, "away": _duz()},
    "GRF": {"home": _duz(), "away": _duz()},
    "KAV": {"home": _duz(), "away": _duz()},

    # -- Japan Rugby League One (all solid, no pattern) --
    "BRT": {"home": _duz(), "away": _duz()},
    "HKL": {"home": _duz(), "away": _duz()},
    "KKS": {"home": _duz(), "away": _duz()},
    "KUB": {"home": _duz(), "away": _duz()},
    "MHH": {"home": _duz(), "away": _duz()},
    "MSD": {"home": _duz(), "away": _duz()},
    "SWK": {"home": _duz(), "away": _duz()},
    "SBR": {"home": _duz(), "away": _duz()},
    "TSG": {"home": _duz(), "away": _duz()},
    "TBL": {"home": _duz(), "away": _duz()},
    "TYV": {"home": _duz(), "away": _duz()},
    "YCE": {"home": _duz(), "away": _duz()},
    "URD": {"home": _duz(), "away": _duz()},
    "GRT": {"home": _duz(), "away": _duz()},

    # -- Other (single-club leagues) --
    "BLL": {"home": _duz(), "away": _duz()},
}
