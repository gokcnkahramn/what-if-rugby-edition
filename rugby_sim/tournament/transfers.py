"""Season-mode club transfer window (Phase 1: summer window only).

Scope, confirmed with the user: Season mode CLUB teams only (nations never
have contracts/transfers). Movement is cross-league - a club in any of the 7
leagues can sign a free agent from any other of the 7 leagues, not just its
own league - but each club's own cap room is checked against its OWN
league's real cap (currency never gets converted/compared across leagues).

Model ("Model A", agreed with the user): realistic salary + contract length,
no football-style transfer-fee market. An out-of-contract player
(`contract_years_left <= 0`) is a free agent, signable by any club with cap
room for a salary offer, no fee. An in-contract player can only move via a
"buy-out" of their remaining salary (a flat multiple of the salary times the
years left) - the realistic mechanic real clubs actually use, rather than an
invented transfer-fee market.

## What's real vs. heuristic (never blur the two - project-wide rule)

Real, publicly known salary caps (confirmed live via web search):
- Premiership Rugby (PRL): GBP 6,400,000 per club (2025-26, unchanged 2026-27).
- Top 14 (LNR "masse salariale"): EUR 10,700,000 per club (2025-26 base cap;
  clubs can run higher via real credits/exemptions the LNR grants - not
  modelled here, this is the published baseline figure only).
URC and Super Rugby Pacific do not publish a single comparable hard-currency
squad cap the way PRL/LNR do (SRP uses a result-based spending control, URC
clubs are centrally part-funded by their unions) - their cap figures below
are this project's own HEURISTIC placeholder, clearly labeled as such, not a
real published number. Pro D2, Currie Cup, and Japan Rugby League One are
ALL heuristic placeholders too (a live web search for a published Pro D2
figure came back empty - LNR doesn't appear to publish Pro D2's own cap the
way it does Top 14's - so Pro D2's heuristic is pinned to roughly a third of
Top 14's REAL figure per the user's own estimate, not an independently
confirmed number; Currie Cup and JRLO have no comparable published cap at
all, same situation as URC/Super Rugby). Each league's cap is in that
league's OWN real local currency (GBP/EUR/ZAR/JPY as noted per entry below) -
`cap_space`/`estimate_salary` never convert between them, by design (see
module docstring above), so these absolute numbers are only ever compared
within their own league, never across leagues.

Per-player `salary` and `contract_years_left` are ALWAYS a heuristic
(no real contract database exists) - derived deterministically from the
player's own name+nation so the same player gets the same contract state
every time their pool is rebuilt within one season run.

## Nationality-based eligibility quotas - what's real vs. approximated

The user asked for real domestic-league foreign-player/eligibility quotas
(English Premiership's EQP rule, French Top 14/Pro D2's JIFF rule, URC's
per-country foreign limits, Super Rugby Pacific's per-country foreign
limits, Currie Cup's foreign limit, Japan Rugby League One's category
system). None of the real rules this maps to are actually nationality rules
in the strict sense - EQP is "qualified to play for England" (birth/
residency/ancestry, not just a passport), and JIFF is "trained in France
before age 21 for 3+ years" (a youth-academy history fact, independent of
passport nationality). This project has neither of those facts for any
player - what it DOES have, as of the `real_nation` field below, is each
club player's REAL individual nationality flag code (sourced live from
their own club's current Wikipedia squad listing, see
`club_pool_builder.py`'s `_club_squad_nationalities`/`_match_real_nation`,
and `uncapped_pool.py`'s pre-existing `_parse_senior_squad`). A real
nationality is the closest available real-data PROXY for EQP/JIFF
eligibility - not the same fact, but a real one, not a fabricated one (a
player who is NOT a passport-holder of the home country is also virtually
never EQP/JIFF-qualified in practice, so the proxy under-counts eligible
players only in the rarer ancestry/long-residency/academy-trainee cases).
This is used below ONLY for the leagues where this proxy is both
real-nationality-shaped (per-country squad limits, not a youth-academy
fact) and has usable match coverage - confirmed live across 5 clubs across
5 leagues while building this: Premiership/Top 14/URC/Currie Cup clubs
matched real_nation for roughly 76-84% of their own squad (Leicester Tigers
47/62, Stade Toulousain 127/151, Stormers 69/89, Cheetahs 52/65), but Japan
Rugby League One (Kobelco Kobe Steelers) matched 0/43 - that league's
Wikipedia squad pages don't carry the same parseable nationality rows, so
JRLO's real category system (A1/A2/B/C) is NOT implemented here, same
honest-gap treatment as before. A player left `real_nation=None` (no
confident match) is NEVER counted as foreign below - counting an unmatched
player as foreign would silently convert a parsing gap into a false
quota rejection, the opposite of this project's own data-honesty rule; it
is excluded from the quota calculation entirely (treated as neither
domestic nor foreign) rather than guessed either way.

Per-league/per-club-country foreign-squad limits implemented below (full
registered squad, not the real matchday-23 sub-rules, which this project
has no per-match squad-selection concept to apply them to):
- Top 14 / Pro D2 (France): JIFF proxied by real_nation != "FRA".
- URC: home country depends on the specific CLUB, not just the league (it
  spans 5 unions) - see `CLUB_HOME_FLAG` below. Limits approximate the real
  per-union sub-rules (Ireland strictest at 3, South Africa/Wales looser,
  Scotland/Italy loosest) - this project has no concept of "which position"
  a squad slot occupies at signing time to also model the real "no 2
  foreign in the same position" refinement, so only the headline squad
  count is enforced.
- Super Rugby Pacific: New Zealand/Australian clubs only (Fijian Drua/Moana
  Pasifika have no real foreign cap - multi-nation Pacific squads by
  design, deliberately left unlisted below).
- Currie Cup: always South Africa; proxies the real "max 5 registered
  foreign" rule (the real PDI/transformation quota is a separate, different
  fact this project has no data for, and is NOT implemented).
- Premiership: EQP is a matchday-squad-average rule this project has no
  matchday-selection concept for, so no new squad-wide cap is added here -
  unchanged from before (just the pre-existing Marquee mechanic, below).
- Japan Rugby League One: explicitly NOT implemented (see match-rate note
  above) - this project's own cross-league signing logic lets a club here
  sign anyone, same as before this feature existed.

The one exception that needs no nationality data at all is the
Premiership's "Marquee Player" cap exemption, implemented further below -
it's a club-level choice of ONE named player whose salary is excluded from
their own cap check.

## Phase 2: real matchday-squad (23-man) EQP/JIFF average, below

The real EQP (Premiership) and JIFF (Top 14/Pro D2) rules aren't a
squad-wide registration cap at all (that's what the previous section
implements for every OTHER league) - they're a SEASON-LONG AVERAGE across
every matchday-23 a club actually fields, using the exact same `real_nation`
proxy as above (ENG for EQP, FRA for JIFF). This is computed read-only and
POST-HOC, in `club_leagues.run_real_club`, straight off each already-played
regular-season `MatchResult`'s own `.home.lineup`/`.away.lineup` (the real
23 that match's own squad-selection logic picked) - this module never
reaches into squad selection to enforce it, same "display-only derived
stat, never feeds back into simulation" discipline `rating10` already
follows elsewhere in this project.

Real sanction when a club's season average falls short, and how each is
(or isn't) modelled:
- Top 14 / Pro D2 (JIFF < 16, or < 14 in a club's first season in that
  specific league): a REAL league-table points deduction (published range:
  2 to 6 points, scaled by how far short the average fell) - implemented
  below as an actual `Standings` row penalty (`apply_qualification_penalties`),
  since the real sanction genuinely IS a competitive points deduction.
- Premiership (EQP < 15): the real sanction is a federation REVENUE cut,
  not a points deduction - this project has no club-finance system to
  subtract real money from, and substituting a fake points deduction would
  misrepresent a financial penalty as a competitive one (a user could
  wrongly read a docked Premiership club as having actually lost points it
  never lost on the pitch). Deliberately implemented as a reported
  compliance flag only (season average, threshold, met/not-met) with NO
  standings effect for this league - the honest choice between the two
  options this project can actually model.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..models.player import Player
from ..models.position import Position

# Real home-flag code for clubs whose own LEAGUE spans multiple real
# countries (URC, Super Rugby Pacific) - needed because, unlike Top 14/
# Pro D2 (always France) or Currie Cup (always South Africa), a URC or
# Super Rugby club's own "home" country for a foreign-quota check depends
# on which specific club it is. Flag codes match the same real Wikipedia
# convention `club_pool_builder.py`'s `real_nation` already uses. Fijian
# Drua/Moana Pasifika and any club not listed here get no squad-wide
# foreign cap at all (see module docstring).
CLUB_HOME_FLAG: Dict[str, str] = {
    # URC - Ireland
    "CON": "IRE", "LEN": "IRE", "MUN": "IRE", "ULS": "IRE",
    # URC - South Africa
    "BUL": "RSA", "LNS": "RSA", "SHA": "RSA", "STO": "RSA",
    # URC - Wales
    "CDF": "WAL", "DRA": "WAL", "OSP": "WAL", "SCA": "WAL",
    # URC - Scotland
    "EDI": "SCO", "GLA": "SCO",
    # URC - Italy
    "BEN": "ITA", "ZEB": "ITA",
    # Super Rugby Pacific - New Zealand
    "BLU": "NZL", "CHF": "NZL", "CRU": "NZL", "HIG": "NZL", "HUR": "NZL",
    # Super Rugby Pacific - Australia (Melbourne Rebels included even though
    # defunct after 2024 - harmless, this table is only ever consulted for a
    # club code that's actually in play for the season being built)
    "BRU": "AUS", "FOR": "AUS", "RED": "AUS", "WAR": "AUS", "REB": "AUS",
}

# Leagues where every club shares the same real home country, so no
# per-club lookup is needed (unlike URC/Super Rugby above).
LEAGUE_HOME_FLAG: Dict[str, str] = {
    "top14": "FRA",
    "pro_d2": "FRA",
    "currie_cup": "RSA",
}

# Real-ish squad-wide foreign-player ceiling per home flag (see module
# docstring for which real rule each one approximates, and its caveats).
FOREIGN_LIMIT_BY_HOME_FLAG: Dict[str, int] = {
    "FRA": 13,   # Top 14 / Pro D2 JIFF proxy: real rule caps non-JIFF at 13
    "IRE": 3,    # Irish URC clubs: real rule's strictest sub-case
    "RSA": 5,    # South African URC clubs AND Currie Cup clubs
    "WAL": 5,    # Welsh URC clubs
    "SCO": 6,    # Scottish URC clubs
    "ITA": 6,    # Italian URC clubs
    "NZL": 3,    # NZ Super Rugby clubs
    "AUS": 3,    # Australian Super Rugby clubs
}


def home_flag_for_club(club_code: str, league_key: str) -> Optional[str]:
    """This club's real home nationality flag for a foreign-quota check, or
    `None` for a league/club with no implemented quota (Premiership, Japan
    Rugby League One, Georgia Rugby, Fijian Drua, Moana Pasifika - see
    module docstring)."""
    if club_code in CLUB_HOME_FLAG:
        return CLUB_HOME_FLAG[club_code]
    return LEAGUE_HOME_FLAG.get(league_key)


def foreign_player_limit(club_code: str, league_key: str) -> Optional[int]:
    """`None` means this club/league has no implemented squad-wide foreign
    cap (either a real one this project can't model, like Premiership's
    matchday-average EQP, or a genuinely uncapped real club like Fijian
    Drua) - never a "0" or an unlimited sentinel, an explicit absence."""
    flag = home_flag_for_club(club_code, league_key)
    if flag is None:
        return None
    return FOREIGN_LIMIT_BY_HOME_FLAG.get(flag)


def is_foreign_player(player: Player, club_code: str, league_key: str) -> bool:
    """`False` whenever `real_nation` is unmatched (`None`) - an unmatched
    player is never counted as foreign (see module docstring's data-honesty
    note) - and whenever this club/league has no home flag to compare
    against at all."""
    flag = home_flag_for_club(club_code, league_key)
    if flag is None or not player.real_nation:
        return False
    return player.real_nation != flag


def count_foreign_players(squad: List[Player], club_code: str, league_key: str) -> int:
    return sum(1 for p in squad if is_foreign_player(p, club_code, league_key))


def would_exceed_foreign_quota(squad: List[Player], candidate: Player, club_code: str, league_key: str) -> bool:
    """Whether SIGNING `candidate` onto `squad` would push this club over its
    own real-ish foreign-player ceiling. `False` whenever there's no
    implemented limit, or the candidate isn't foreign in the first place."""
    limit = foreign_player_limit(club_code, league_key)
    if limit is None or not is_foreign_player(candidate, club_code, league_key):
        return False
    return count_foreign_players(squad, club_code, league_key) >= limit


# -- Phase 2: matchday-squad (23-man) EQP/JIFF season average (see module
# docstring's own "Phase 2" section for the real rule each one proxies and
# why Premiership's sanction is NOT a points deduction). --

MATCHDAY_QUALIFICATION_FLAG: Dict[str, str] = {
    "premiership": "ENG",  # EQP proxy
    "top14": "FRA",  # JIFF proxy
    "pro_d2": "FRA",  # JIFF proxy
}

MATCHDAY_QUALIFICATION_THRESHOLD: Dict[str, int] = {
    "premiership": 15,
    "top14": 16,
    "pro_d2": 16,
}

# Real JIFF rule: a club's first season in Top 14/Pro D2 specifically gets a
# reduced threshold (promoted/relegated sides get one season's grace before
# the full 16 applies) - Premiership's EQP rule has no equivalent grace.
FIRST_SEASON_JIFF_THRESHOLD = 14


@dataclass
class ClubQualificationStanding:
    """One club's season-long matchday-23 EQP/JIFF compliance record -
    always read-only/reporting, see module docstring."""
    club: str
    league_key: str
    flag: str
    matches_counted: int
    average: float
    threshold: float
    compliant: bool
    penalty_points: int = 0
    # "none" (compliant, nothing to report), "points_deduction" (Top 14/
    # Pro D2, real sanction, actually applied to `Standings`), or
    # "compliance_only" (Premiership - see module docstring).
    penalty_kind: str = "none"


def _matchday_squad(team) -> List[Player]:
    """The real matchday-23 a `Team` actually fielded for one match - 15
    starters + up to 8 bench, straight off `Team.lineup` (already populated
    by whatever squad-selection logic picked this match's teams - this
    function only reads it, never selects/changes it)."""
    return [slot.player for slot in team.lineup.starters.values()] + list(team.lineup.bench)


def compute_matchday_qualification(
    regular_results: List, league_key: str, first_season_club_names: Optional[set] = None,
) -> Dict[str, ClubQualificationStanding]:
    """Read-only, post-hoc: iterates already-SIMULATED `MatchResult`s'
    `.home.lineup`/`.away.lineup` (see `_matchday_squad`) across one whole
    regular season, averaging each club's own EQP/JIFF-flagged player count
    per matchday-23. Returns `{}` for a league with no implemented rule
    (see `MATCHDAY_QUALIFICATION_FLAG`) - URC/Super Rugby/Currie Cup/JRLO
    have no real matchday-average rule at all (their real constraint is the
    squad-wide cap above), and Japan Rugby League One's category system
    isn't implemented here either (same `real_nation` match-rate gap as the
    squad-wide section above)."""
    flag = MATCHDAY_QUALIFICATION_FLAG.get(league_key)
    if flag is None:
        return {}
    threshold = MATCHDAY_QUALIFICATION_THRESHOLD[league_key]
    per_match_counts: Dict[str, List[int]] = {}
    for result in regular_results:
        for team in (result.home, result.away):
            squad = _matchday_squad(team)
            count = sum(1 for p in squad if p.real_nation == flag)
            per_match_counts.setdefault(team.name, []).append(count)

    report: Dict[str, ClubQualificationStanding] = {}
    for team_name, counts in per_match_counts.items():
        matches_counted = len(counts)
        average = sum(counts) / matches_counted if matches_counted else 0.0
        team_threshold = threshold
        if (
            league_key in ("top14", "pro_d2")
            and first_season_club_names and team_name in first_season_club_names
        ):
            team_threshold = FIRST_SEASON_JIFF_THRESHOLD
        report[team_name] = ClubQualificationStanding(
            club=team_name, league_key=league_key, flag=flag,
            matches_counted=matches_counted, average=round(average, 2),
            threshold=team_threshold, compliant=average >= team_threshold,
        )
    return report


def apply_qualification_penalties(qualification: Dict[str, ClubQualificationStanding], standings) -> None:
    """Applies the real points-deduction sanction for Top 14/Pro D2 only
    (mutates `standings.rows[club].penalty_points`, read by `StandingsRow.
    table_points`) - Premiership rows are left as a compliance-only report,
    see module docstring for why. Deduction scale: linear 2..6 points by how
    far below threshold the season average fell (2 and 6 are the real
    rule's own published floor/ceiling; this project has no finer real step
    function to read the scale from in between)."""
    for row in qualification.values():
        if row.league_key == "premiership":
            if not row.compliant:
                row.penalty_kind = "compliance_only"
            continue
        if row.league_key not in ("top14", "pro_d2") or row.compliant:
            continue
        deficit_fraction = min(max((row.threshold - row.average) / row.threshold, 0.0), 1.0)
        penalty = 2 + round(4 * deficit_fraction)
        row.penalty_points = penalty
        row.penalty_kind = "points_deduction"
        if standings is not None and row.club in standings.rows:
            standings.rows[row.club].penalty_points = penalty


# Real, confirmed-live caps (see module docstring). Heuristic ones are
# clearly flagged as this project's own placeholder.
SALARY_CAP_BY_LEAGUE: Dict[str, float] = {
    "premiership": 6_400_000,  # GBP, real (PRL, 2025-26/2026-27)
    "top14": 10_700_000,  # EUR, real (LNR base cap, 2025-26)
    "urc": 5_500_000,  # GBP-ish heuristic placeholder - URC publishes no single hard cap
    "super_rugby": 5_000_000,  # heuristic placeholder - SRP has no comparable hard cap
    # EUR, heuristic - no published Pro D2 cap found (live web search came up
    # empty), pinned to ~1/3 of Top 14's REAL cap per the user's own estimate.
    "pro_d2": 3_600_000,
    # ZAR, heuristic - Currie Cup is a real lower-budget provincial tier, no
    # published hard cap exists; set meaningfully below URC's own heuristic.
    "currie_cup": 2_500_000,
    # JPY, heuristic - no published JRLO squad-wide cap exists (individual
    # marquee salaries are sometimes reported, but that's a different figure
    # from a whole-squad cap); picked to produce a plausible relative salary
    # spread via the same `estimate_salary` formula every other league uses.
    "japan_league_one": 400_000_000,
}

TYPICAL_SQUAD_SIZE = 35  # roughly how many contracted players share a club's cap

# Heuristic, project-internal (no single real mid-season window date is
# published the way the summer window is). Originally keyed to each
# league's real calendar "quiet patch" (January for the 3 Northern
# Hemisphere leagues, June for Super Rugby Pacific) - but a real, confirmed
# data quirk broke that: `load_real_club_fixtures(league, season="2024")`
# returns one straight Jan-Dec run (fixtures span TWO real seasons' worth
# of months, see `club_registry.py`'s own "Vannes" note), so a fixed
# calendar month could fall on the very FIRST fixture of the block instead
# of its middle. A fraction of the block's own fixture COUNT is immune to
# that - it's always the real midpoint of whatever fixtures this block
# actually contains, regardless of which calendar months they fall in.
MID_SEASON_FRACTION = 0.5


def _player_hash(player: Player) -> int:
    digest = hashlib.sha256(f"{player.name}|{player.nation}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def estimate_salary(player: Player, league_key: str) -> float:
    """Heuristic salary: scales with the player's best-position rating and
    the signing league's own real (or placeholder) cap, so a top player at a
    big-cap club costs meaningfully more than a fringe player at a small one."""
    cap = SALARY_CAP_BY_LEAGUE.get(league_key, SALARY_CAP_BY_LEAGUE["urc"])
    rating = player.rating_at(player.natural_position) / 100
    fraction = rating ** 2.2
    salary = cap * fraction / TYPICAL_SQUAD_SIZE
    return round(salary, -3)  # nearest 1,000 of the league's own currency


def assign_contract(player: Player, league_key: str) -> None:
    """Mutates `player` in place with a deterministic heuristic salary and
    contract length (0-3 years), idempotent for the same player+league."""
    if player.salary is not None and player.contract_years_left is not None:
        return  # already assigned (e.g. re-used across a cup block this season)
    h = _player_hash(player)
    player.contract_years_left = h % 4  # 0..3, 0 = already a free agent
    player.salary = estimate_salary(player, league_key)


def buy_out_cost(player: Player) -> float:
    """Real clubs settle an in-contract departure by paying out the
    remaining deal, not a separate invented 'transfer fee' market."""
    years = player.contract_years_left or 0
    return round((player.salary or 0) * years, -3)


# Premiership-only real mechanic: a club may designate exactly ONE of its
# own contracted players as a "Marquee Player" whose salary sits entirely
# outside the published salary cap (real PRL rule - how clubs can afford a
# genuine superstar signing without blowing the whole squad's budget). This
# needs no nationality data at all (unlike the quota system this module
# explicitly does NOT implement, see module docstring) - it's just an
# explicit per-player flag (`Player.is_marquee`) the user (or an AI club,
# see `simulate_ai_transfer_market`) sets on one of their own squad members.
def effective_cap_spent(squad: List[Player], league_key: str) -> float:
    """Total salary actually counted against the cap - identical to a plain
    sum of every squad member's salary EXCEPT in the Premiership, where the
    first `is_marquee`-flagged player found (there should only ever be one -
    the UI only lets a club flag one at a time) has their salary excluded
    entirely. Any extra flagged players beyond the first still don't get a
    second exemption - the real rule is exactly one marquee slot."""
    marquee_excluded = False
    spent = 0.0
    for p in squad:
        if league_key == "premiership" and p.is_marquee and not marquee_excluded:
            marquee_excluded = True
            continue
        spent += p.salary or 0
    return spent


def cap_space(squad: List[Player], league_key: str) -> float:
    cap = SALARY_CAP_BY_LEAGUE.get(league_key, SALARY_CAP_BY_LEAGUE["urc"])
    return cap - effective_cap_spent(squad, league_key)


@dataclass
class NegotiationResult:
    accepted: bool
    counter_offer: Optional[float]  # None when accepted, or when cap room makes any counter pointless
    market_value: float
    reason: str


def _personality_offset(negotiation_seed: str) -> float:
    digest = hashlib.sha256(negotiation_seed.encode("utf-8")).hexdigest()
    return (int(digest[:8], 16) % 21 - 10) / 100  # -0.10 .. +0.10, deterministic per player


def evaluate_salary_offer(negotiation_seed: str, market_value: float, offer_salary: float, cap_room: float,
                           foreign_quota_blocked: bool = False) -> NegotiationResult:
    """The counter-offer mechanic (requested after Phase 1 shipped): a real
    transfer negotiation isn't a single take-it-or-leave-it number - the
    buying club proposes a salary, the player's side accepts, rejects, or
    comes back with a number of their own. Hard, real-world constraints,
    checked FIRST, before any player-side preference, blocking the signing
    outright with no counter: a club literally cannot register a contract
    that pushes it over its salary cap, and (new) cannot register it if
    doing so would exceed its own real-ish foreign-player quota (see module
    docstring's `FOREIGN_LIMIT_BY_HOME_FLAG` section) - `foreign_quota_blocked`
    is computed by the CALLER (`would_exceed_foreign_quota`, which needs the
    candidate + the club's current squad, neither of which this function
    takes) and passed in as a plain bool so this function stays about
    negotiation math only.
    `negotiation_seed` (e.g. "{name}|{nation}") drives a deterministic
    per-player "personality" so the same player negotiates the same way
    every time, without needing the full `Player` object over the wire.
    """
    if offer_salary > cap_room:
        return NegotiationResult(
            accepted=False, counter_offer=None, market_value=market_value,
            reason="salary cap room exceeded - this contract cannot be registered",
        )
    if foreign_quota_blocked:
        return NegotiationResult(
            accepted=False, counter_offer=None, market_value=market_value,
            reason="this club's foreign-player quota is already full - this signing cannot be registered",
        )

    ratio = offer_salary / market_value if market_value else 1.0
    personality = _personality_offset(negotiation_seed)
    acceptance_threshold = 1.0 + personality  # e.g. 0.90 .. 1.10 of market value

    if ratio >= acceptance_threshold:
        return NegotiationResult(True, None, market_value, "offer meets or beats their asking price")

    # Reject, but come back with a real counter - roughly their threshold,
    # nudged toward the buyer's own offer so repeated rounds converge.
    counter = round(market_value * acceptance_threshold * 0.6 + offer_salary * 0.4, -3)
    counter = min(counter, cap_room)  # never counter with a number the buyer couldn't legally pay anyway
    return NegotiationResult(False, counter, market_value, "below their asking price - see counter_offer")


def evaluate_buy_out(negotiation_seed: str, market_value: float, buy_out_fee: float,
                      salary_offer: float, cap_room: float, foreign_quota_blocked: bool = False) -> dict:
    """An in-contract player's move = a FIXED buy-out (real clubs don't
    negotiate down someone else's existing contract value, see module
    docstring) PLUS a negotiable new salary at the buying club - the same
    counter-offer mechanic (and the same foreign-quota hard check) as a free
    agent applies to that salary only."""
    salary_result = evaluate_salary_offer(negotiation_seed, market_value, salary_offer, cap_room, foreign_quota_blocked)
    return {
        "buy_out_fee": buy_out_fee,
        "accepted": salary_result.accepted,
        "counter_offer": salary_result.counter_offer,
        "market_value": salary_result.market_value,
        "reason": salary_result.reason,
    }


def find_cross_league_free_agents(club_pools: Dict[str, object], club_registry: Dict[str, object],
                                   year: int, exclude_club_code: Optional[str] = None) -> List[Player]:
    """Scans every club in every one of the 7 leagues (per the user's own
    "sadece lig içi değil ligler arası" requirement) for players whose
    heuristic contract has already expired. `club_pools`/`club_registry`
    are passed in (not imported here) to keep this module free of a
    `tournament -> data` import, same layering `season.py` already uses."""
    free_agents: List[Player] = []
    for code, entry in club_registry.items():
        if code == exclude_club_code:
            continue
        try:
            pool = club_pools[code](season=str(year))
        except TypeError:
            pool = club_pools[code]()
        for p in pool:
            assign_contract(p, entry.league)
            if p.contract_years_left == 0:
                p.notes = (p.notes + " " if p.notes else "") + f"(free agent, ex-{entry.name})"
                free_agents.append(p)
    return free_agents


def find_cross_league_buyout_candidates(club_pools: Dict[str, object], club_registry: Dict[str, object],
                                         year: int, exclude_club_code: Optional[str] = None,
                                         top_n: int = 25) -> List[Player]:
    """Every other club's best in-contract players (by natural-position
    rating), for the summer window's "negotiate a buy-out" panel - a
    separate pass from `find_cross_league_free_agents` since a buy-out
    target is the OPPOSITE contract state (still under contract)."""
    candidates: List[Player] = []
    for code, entry in club_registry.items():
        if code == exclude_club_code:
            continue
        try:
            pool = club_pools[code](season=str(year))
        except TypeError:
            pool = club_pools[code]()
        for p in pool:
            assign_contract(p, entry.league)
            if (p.contract_years_left or 0) > 0:
                p.notes = (p.notes + " " if p.notes else "") + f"(under contract at {entry.name})"
                candidates.append(p)
    candidates.sort(key=lambda p: p.rating_at(p.natural_position), reverse=True)
    return candidates[:top_n]


def simulate_ai_transfer_market(club_pools: Dict[str, object], club_registry: Dict[str, object],
                                 year: int, exclude_club_code: Optional[str] = None) -> tuple:
    """AI clubs transacting AMONG THEMSELVES, not just making offers to the
    user (the user's own explicit follow-up requirement) - every club's
    free agents (cross-league, same pool the user negotiates over) can move
    to another AI club this summer, deterministically (same seed -> same
    market every time), respecting the SAME hard salary-cap rule the user
    is held to.

    Returns `(rosters, moves)`:
    - `rosters`: club DISPLAY NAME -> its post-market squad (only clubs
      whose squad actually changed are included - everyone else keeps using
      the normal fresh `CLUB_POOLS` fetch, see `roster_overrides`).
    - `moves`: plain-dict transfer log entries, same shape the "Transfers"
      tab already renders.
    """
    codes = sorted(c for c in club_registry if c != exclude_club_code)
    rosters: Dict[str, List[Player]] = {}
    for code in codes:
        entry = club_registry[code]
        try:
            pool = club_pools[code](season=str(year))
        except TypeError:
            pool = club_pools[code]()
        for p in pool:
            assign_contract(p, entry.league)
        rosters[code] = pool

    moves: List[dict] = []
    # A real person can only sign one deal in one window - guards against
    # BOTH an identity being considered twice (the dataset is known to
    # carry duplicate rows for the same real player, see `club_registry.py`/
    # `pool_builder.py`'s own "duplicate player ids" notes elsewhere in this
    # project) and this function's own loop ever revisiting the same
    # player once they've already moved clubs this pass.
    moved_identities: set = set()
    for code in codes:
        entry = club_registry[code]
        free_agents = [p for p in rosters[code] if p.contract_years_left == 0]
        for p in free_agents:
            identity = (p.name, p.nation)
            if identity in moved_identities:
                continue
            h = _player_hash(p)
            if h % 3 != 0:  # roughly a third of free agents actually move this window
                continue
            dest_code = codes[(h // 3) % len(codes)]
            if dest_code == code:
                continue
            dest_entry = club_registry[dest_code]
            new_salary = estimate_salary(p, dest_entry.league)
            if new_salary > cap_space(rosters[dest_code], dest_entry.league):
                continue  # same hard cap rule the user is held to - no exceptions
            if would_exceed_foreign_quota(rosters[dest_code], p, dest_code, dest_entry.league):
                continue  # AI clubs obey the same real foreign-player quota as the user
            rosters[code].remove(p)
            p.salary = new_salary
            p.contract_years_left = 2
            p.notes = (p.notes + " " if p.notes else "") + f"(signed by {dest_entry.name})"
            rosters[dest_code].append(p)
            moved_identities.add(identity)
            moves.append({
                "player_name": p.name, "from_club": entry.name, "to_club": dest_entry.name,
                "salary_offer": new_salary, "buy_out_fee": 0,
            })

    # Second pass: AI clubs buying OUT an in-contract player from another AI
    # club (the user's own follow-up: "kendi aralarında da yapmaları
    # lazım" wasn't scoped to free agents only) - much rarer than a free
    # free-agent signing (real buy-outs are a bigger, less common move than
    # a free transfer), same hard cap rule, and the fixed buy-out fee is
    # logged (never negotiated - see `evaluate_buy_out`'s own docstring)
    # even though no in-game "budget" actually pays it out here.
    for code in codes:
        entry = club_registry[code]
        in_contract = [p for p in rosters[code] if (p.contract_years_left or 0) > 0]
        for p in in_contract:
            identity = (p.name, p.nation)
            if identity in moved_identities:
                continue
            h = _player_hash(p)
            if h % 10 != 0:  # buy-outs are far rarer than free-agent moves
                continue
            dest_code = codes[(h // 10) % len(codes)]
            if dest_code == code:
                continue
            dest_entry = club_registry[dest_code]
            buy_out_fee = buy_out_cost(p)
            new_salary = estimate_salary(p, dest_entry.league)
            if new_salary > cap_space(rosters[dest_code], dest_entry.league):
                continue  # same hard cap rule - no exceptions
            if would_exceed_foreign_quota(rosters[dest_code], p, dest_code, dest_entry.league):
                continue  # same real foreign-player quota as the user's own signings
            rosters[code].remove(p)
            p.salary = new_salary
            p.contract_years_left = 2
            p.notes = (p.notes + " " if p.notes else "") + f"(bought out by {dest_entry.name})"
            rosters[dest_code].append(p)
            moved_identities.add(identity)
            moves.append({
                "player_name": p.name, "from_club": entry.name, "to_club": dest_entry.name,
                "salary_offer": new_salary, "buy_out_fee": buy_out_fee,
            })

    changed_rosters = {club_registry[code].name: squad for code, squad in rosters.items()
                        if any(m["from_club"] == club_registry[code].name or m["to_club"] == club_registry[code].name for m in moves)}
    return changed_rosters, moves


def _position_gaps(squad: List[Player]) -> List[Position]:
    covered = {p.natural_position for p in squad}
    return [pos for pos in Position if pos not in covered]


def ensure_position_coverage(squad: List[Player], league_wide_pool: List[Player], league_key: str,
                              club_code: Optional[str] = None) -> List[Player]:
    """Season mode's "AI squads keep their own real players, but fill any
    gap" option: if a club's real squad has literally zero players at some
    position, pull in a real player (from elsewhere in the same league's
    combined pool) who naturally plays it - same hard cap rule (and, when
    `club_code` is given, same real foreign-player quota) as every other
    signing in this module. `club_code` is optional (not every caller of
    this function necessarily has one to hand) - omitting it just skips the
    quota check, same "no context, no guess" pattern as the negotiate
    endpoint above."""
    squad = list(squad)
    in_squad_names = {p.name for p in squad}
    for pos in _position_gaps(squad):
        candidates = sorted(
            (p for p in league_wide_pool if p.name not in in_squad_names and p.natural_position == pos),
            key=lambda p: p.rating_at(pos), reverse=True,
        )
        for candidate in candidates:
            assign_contract(candidate, league_key)
            if (candidate.salary or 0) <= cap_space(squad, league_key) and not (
                club_code and would_exceed_foreign_quota(squad, candidate, club_code, league_key)
            ):
                squad.append(candidate)
                in_squad_names.add(candidate.name)
                break
    return squad


def simulate_random_ai_squads(club_pools: Dict[str, object], club_registry: Dict[str, object],
                               year: int, league_key: str, exclude_club_code: Optional[str] = None) -> Dict[str, List[Player]]:
    """Season mode's "AI clubs are built completely at random" option: every
    real player in this league (ACROSS every club in it) goes into one
    shared pool, then gets dealt out to the league's clubs (excluding the
    user's own, if they're drafting theirs separately) deterministically -
    first guaranteeing every club has at least 1 player per position, then
    filling out the rest of a normal-sized squad - always inside that
    club's own real salary cap AND real foreign-player quota, same hard
    rules as everywhere else in this module."""
    league_codes = sorted(
        code for code, entry in club_registry.items()
        if entry.league == league_key and code != exclude_club_code
    )
    if not league_codes:
        return {}

    all_players: List[Player] = []
    for code in league_codes:
        entry = club_registry[code]
        try:
            pool = club_pools[code](season=str(year))
        except TypeError:
            pool = club_pools[code]()
        for p in pool:
            assign_contract(p, league_key)
        all_players.extend(pool)
    all_players.sort(key=lambda p: _player_hash(p))  # deterministic shuffle

    rosters: Dict[str, List[Player]] = {code: [] for code in league_codes}
    remaining = list(all_players)

    def _fits(code: str, p: Player) -> bool:
        return (p.salary or 0) <= cap_space(rosters[code], league_key) and not would_exceed_foreign_quota(
            rosters[code], p, code, league_key,
        )

    # Pass 1: guarantee every club covers every position at least once.
    for i, code in enumerate(league_codes):
        for pos in Position:
            pick = next((p for p in remaining if p.natural_position == pos and _fits(code, p)), None)
            if pick is not None:
                rosters[code].append(pick)
                remaining.remove(pick)

    # Pass 2: deal out the rest round-robin while there's cap room/players left.
    idx = 0
    stall_count = 0
    while remaining and stall_count < len(league_codes):
        code = league_codes[idx % len(league_codes)]
        idx += 1
        pick = next((p for p in remaining if _fits(code, p)), None)
        if pick is None:
            stall_count += 1  # this club has no room (cap or quota) for anything left - try the next club
            continue
        stall_count = 0
        rosters[code].append(pick)
        remaining.remove(pick)

    return {club_registry[code].name: squad for code, squad in rosters.items()}


@dataclass
class TransferOffer:
    player_name: str
    from_club: str
    to_club: str
    salary_offer: float
    buy_out_fee: float = 0.0  # 0 for a free agent, remaining-contract payout otherwise
    accepted: Optional[bool] = None  # None = pending (only meaningful for AI->user offers)


@dataclass
class TransferWindow:
    """One club's view of the summer transfer window: their own squad/cap
    room, the league-wide free-agent pool, and a log of what happened -
    this is what the new "Transfers" Season sidebar tab renders."""

    club_code: str
    league_key: str
    squad: List[Player]
    free_agents: List[Player] = field(default_factory=list)
    log: List[TransferOffer] = field(default_factory=list)

    def cap_room(self) -> float:
        return cap_space(self.squad, self.league_key)

    def sign_free_agent(self, player: Player) -> TransferOffer:
        if player.contract_years_left:
            raise ValueError(f"{player.name} is still under contract - use buy_out_cost instead")
        salary = estimate_salary(player, self.league_key)
        offer = TransferOffer(
            player_name=player.name,
            from_club="free agent",
            to_club=self.club_code,
            salary_offer=salary,
        )
        player.salary = salary
        player.contract_years_left = 2  # fresh standard-length deal on signing
        self.squad.append(player)
        self.free_agents = [p for p in self.free_agents if p.name != player.name]
        self.log.append(offer)
        return offer

    def receive_ai_offer(self, player: Player, from_club: str, salary_offer: float) -> TransferOffer:
        """An AI-controlled club bidding for one of THIS club's own players
        (the "AI should be able to offer to us too" requirement)."""
        buy_out = buy_out_cost(player)
        offer = TransferOffer(
            player_name=player.name,
            from_club=self.club_code,
            to_club=from_club,
            salary_offer=salary_offer,
            buy_out_fee=buy_out,
        )
        self.log.append(offer)
        return offer

    def resolve_ai_offer(self, offer: TransferOffer, accept: bool) -> None:
        offer.accepted = accept
        if accept:
            self.squad = [p for p in self.squad if p.name != offer.player_name]
