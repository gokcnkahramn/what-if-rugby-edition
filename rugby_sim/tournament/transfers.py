"""Season-mode club transfer window (Phase 1: summer window only).

Scope, confirmed with the user: Season mode CLUB teams only (nations never
have contracts/transfers). Movement is cross-league - a club in any of the 4
leagues can sign a free agent from any other of the 4 leagues, not just its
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
real published number.

Per-player `salary` and `contract_years_left` are ALWAYS a heuristic
(no real contract database exists) - derived deterministically from the
player's own name+nation so the same player gets the same contract state
every time their pool is rebuilt within one season run.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..models.player import Player
from ..models.position import Position

# Real, confirmed-live caps (see module docstring). Heuristic ones are
# clearly flagged as this project's own placeholder.
SALARY_CAP_BY_LEAGUE: Dict[str, float] = {
    "premiership": 6_400_000,  # GBP, real (PRL, 2025-26/2026-27)
    "top14": 10_700_000,  # EUR, real (LNR base cap, 2025-26)
    "urc": 5_500_000,  # heuristic placeholder - URC publishes no single hard cap
    "super_rugby": 5_000_000,  # heuristic placeholder - SRP has no comparable hard cap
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


def cap_space(squad: List[Player], league_key: str) -> float:
    cap = SALARY_CAP_BY_LEAGUE.get(league_key, SALARY_CAP_BY_LEAGUE["urc"])
    spent = sum(p.salary or 0 for p in squad)
    return cap - spent


@dataclass
class NegotiationResult:
    accepted: bool
    counter_offer: Optional[float]  # None when accepted, or when cap room makes any counter pointless
    market_value: float
    reason: str


def _personality_offset(negotiation_seed: str) -> float:
    digest = hashlib.sha256(negotiation_seed.encode("utf-8")).hexdigest()
    return (int(digest[:8], 16) % 21 - 10) / 100  # -0.10 .. +0.10, deterministic per player


def evaluate_salary_offer(negotiation_seed: str, market_value: float, offer_salary: float, cap_room: float) -> NegotiationResult:
    """The counter-offer mechanic (requested after Phase 1 shipped): a real
    transfer negotiation isn't a single take-it-or-leave-it number - the
    buying club proposes a salary, the player's side accepts, rejects, or
    comes back with a number of their own. Hard, real-world constraint:
    a club literally cannot register a contract that pushes it over its
    salary cap (not a soft warning) - that's checked FIRST, before any
    player-side preference, and blocks the signing outright, no counter.
    `negotiation_seed` (e.g. "{name}|{nation}") drives a deterministic
    per-player "personality" so the same player negotiates the same way
    every time, without needing the full `Player` object over the wire.
    """
    if offer_salary > cap_room:
        return NegotiationResult(
            accepted=False, counter_offer=None, market_value=market_value,
            reason="salary cap room exceeded - this contract cannot be registered",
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
                      salary_offer: float, cap_room: float) -> dict:
    """An in-contract player's move = a FIXED buy-out (real clubs don't
    negotiate down someone else's existing contract value, see module
    docstring) PLUS a negotiable new salary at the buying club - the same
    counter-offer mechanic as a free agent applies to that salary only."""
    salary_result = evaluate_salary_offer(negotiation_seed, market_value, salary_offer, cap_room)
    return {
        "buy_out_fee": buy_out_fee,
        "accepted": salary_result.accepted,
        "counter_offer": salary_result.counter_offer,
        "market_value": salary_result.market_value,
        "reason": salary_result.reason,
    }


def find_cross_league_free_agents(club_pools: Dict[str, object], club_registry: Dict[str, object],
                                   year: int, exclude_club_code: Optional[str] = None) -> List[Player]:
    """Scans every club in every one of the 4 leagues (per the user's own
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


def ensure_position_coverage(squad: List[Player], league_wide_pool: List[Player], league_key: str) -> List[Player]:
    """Season mode's "AI squads keep their own real players, but fill any
    gap" option: if a club's real squad has literally zero players at some
    position, pull in a real player (from elsewhere in the same league's
    combined pool) who naturally plays it - same hard cap rule as every
    other signing in this module, never exceeding the league's real cap."""
    squad = list(squad)
    in_squad_names = {p.name for p in squad}
    for pos in _position_gaps(squad):
        candidates = sorted(
            (p for p in league_wide_pool if p.name not in in_squad_names and p.natural_position == pos),
            key=lambda p: p.rating_at(pos), reverse=True,
        )
        for candidate in candidates:
            assign_contract(candidate, league_key)
            if (candidate.salary or 0) <= cap_space(squad, league_key):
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
    club's own real salary cap, same hard rule as everywhere else."""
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

    # Pass 1: guarantee every club covers every position at least once.
    for i, code in enumerate(league_codes):
        for pos in Position:
            pick = next((p for p in remaining if p.natural_position == pos
                         and (p.salary or 0) <= cap_space(rosters[code], league_key)), None)
            if pick is not None:
                rosters[code].append(pick)
                remaining.remove(pick)

    # Pass 2: deal out the rest round-robin while there's cap room/players left.
    idx = 0
    while remaining:
        code = league_codes[idx % len(league_codes)]
        idx += 1
        pick = next((p for p in remaining if (p.salary or 0) <= cap_space(rosters[code], league_key)), None)
        if pick is None:
            if all(cap_space(rosters[c], league_key) < min((p.salary or 0) for p in remaining) for c in league_codes):
                break  # no club anywhere has room for even the cheapest remaining player
            continue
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
