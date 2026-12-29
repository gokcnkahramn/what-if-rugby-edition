// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Season mode (12c) =====================
// Thin orchestration layer over existing tournament-mode rendering
// (`renderTournamentProgress`/`renderTournamentReport`,
// `collapsibleHtml`/`wireCollapsibles`) - not a parallel UI. v1 is
// non-interactive: every block is fully auto-simmed server-side
// (`/api/season/<id>/play_block`), one block at a time, with a
// "Continue to <next block>" button driving the season forward.
let seasonSessionId = null;
let seasonInitialized = false;

// 13b: Season mode reworked to be fully interactive, like Tournament mode -
// pick one nation as "my team", draft it from the WIDEST real pool (capped
// internationals + 12d/13a's uncapped club players, via
// `/api/season/start` with no `my_team` yet - that first call just returns
// the plan + pool to draft from), then start the season for real with
// `my_team` + the drafted squad's player ids: every one of that nation's
// own fixtures, across every chained block, pauses on the exact same
// live-match UI (`renderLiveMatchState`) Tournament mode's `my_team`
// fixtures use, while every other nation auto-drafts/auto-sims unattended
// and blocks auto-advance with no manual "play next block" click.
let seasonNation = null; // display name of the drafted nation/club, once planned
let seasonBuilder = null; // TeamBuilder drafting my_team's matchday-23
let seasonTeamKindActive = "nation"; // "nation" | "club" - which kind the CURRENT plan/session is
let seasonTransferWindow = null; // club mode's summer transfer window data (cap/free agents/AI offers)
let seasonDraftPoolHandle = null; // {addPlayerToPool} - lets a late-accepted negotiation (buy-out) join the draft pool
let seasonAiSquadMode = "real"; // "real" | "random" - how AI clubs' squads are built, draft mode only

async function enterSeasonMode() {
  navTo("screen-season", "Season mode", () => { showScreen("screen-season"); renderActiveEngineNote(); });
  randomizeBackground();
  if (seasonInitialized) return;
  seasonInitialized = true;

  const nationSel = document.getElementById("season-nation-select");
  const nationLogo = document.getElementById("season-nation-logo");
  // Barbarians/Lions/Pacific Islanders are real invitational sides, not
  // real unions with a real annual calendar - `SeasonPlan` has no real
  // tournament blocks to resolve for them at all (they were already
  // non-functional here, just confusingly still listed - the user's own
  // reported feedback).
  const seasonEligibleUnions = UNIONS.filter(u => !SEASON_INELIGIBLE_CODES.has(u.code));
  nationSel.innerHTML = seasonEligibleUnions.map(u => `<option value="${u.code}">${u.code} - ${u.name}</option>`).join("");
  const updateNationLogo = () => { nationLogo.innerHTML = logoImgHtml(nationSel.value, 24); };
  nationSel.onchange = updateNationLogo;
  updateNationLogo();
  document.getElementById("season-random-nation-btn").onclick = () => {
    nationSel.value = seasonEligibleUnions[Math.floor(Math.random() * seasonEligibleUnions.length)].code;
    updateNationLogo();
  };

  // Nation-vs-club toggle (Phase 5): same screen, same downstream
  // areas/handlers, just a different source for "which team is mine" and a
  // different `/api/season/start` discriminator (`team_kind`).
  let seasonTeamKind = "nation";
  const clubLeagueSel = document.getElementById("season-league-select");
  const clubSel = document.getElementById("season-club-select");
  const clubLogo = document.getElementById("season-club-logo");
  const updateClubLogo = () => { clubLogo.innerHTML = logoImgHtml(clubSel.value, 24); };
  const refreshClubsForLeague = () => {
    const league = CLUB_LEAGUES.find(l => l.key === clubLeagueSel.value);
    const clubs = league ? league.clubs : [];
    clubSel.innerHTML = clubs.map(c => `<option value="${c.code}">${c.name}</option>`).join("");
    updateClubLogo();
  };
  if (CLUB_LEAGUES.length) {
    clubLeagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
    refreshClubsForLeague();
  }
  clubLeagueSel.onchange = refreshClubsForLeague;
  clubSel.onchange = updateClubLogo;
  document.getElementById("season-random-club-btn").onclick = () => {
    const opts = Array.from(clubSel.options);
    if (opts.length) { clubSel.value = opts[Math.floor(Math.random() * opts.length)].value; updateClubLogo(); }
  };
  const applySeasonKindVisibility = () => {
    document.getElementById("season-nation-row").classList.toggle("hidden", seasonTeamKind !== "nation");
    document.getElementById("season-club-row").classList.toggle("hidden", seasonTeamKind !== "club");
    // Squad-mode choice (draft vs. original squad) is club-only, per the
    // user's own explicit confirmation: nations keep their existing,
    // unchanged draft-only flow.
    document.getElementById("season-squad-mode-row").classList.toggle("hidden", seasonTeamKind !== "club");
  };
  document.getElementById("season-kind-nation").onchange = () => { seasonTeamKind = "nation"; applySeasonKindVisibility(); };
  document.getElementById("season-kind-club").onchange = () => { seasonTeamKind = "club"; applySeasonKindVisibility(); };
  applySeasonKindVisibility();
  // "AI squad mode" (real vs. fully random) only matters once the user is
  // actually drafting their own squad from the pool - if they're playing
  // with their own original squad, every AI club keeps its own too.
  const applySquadModeVisibility = () => {
    const mode = document.querySelector('input[name="season-squad-mode"]:checked').value;
    document.getElementById("season-ai-squad-mode-area").classList.toggle("hidden", mode !== "draft");
  };
  document.getElementById("season-squad-mode-draft").onchange = applySquadModeVisibility;
  document.getElementById("season-squad-mode-original").onchange = applySquadModeVisibility;
  applySquadModeVisibility();
  // Restart, reachable from within an in-progress or finished season, not
  // just by navigating away and back (user's own request - Tournament
  // mode/Season mode specifically, no other mode needs this). Re-shows the
  // union/year picker and wipes every downstream area, same clearing this
  // screen's own "Find this union's real blocks" button already does on a
  // fresh plan, plus un-hiding the setup sections that step hides once a
  // squad is drafted.
  document.getElementById("season-restart-btn").onclick = () => {
    seasonSessionId = null;
    seasonNation = null;
    seasonBuilder = null;
    for (const id of ["season-blocks-area", "season-uncapped-pool", "season-draft-area", "season-live-area", "season-report", "season-progress"]) {
      const el = document.getElementById(id);
      if (el) el.innerHTML = "";
    }
    document.getElementById("season-setup-area").style.display = "";
    document.getElementById("season-blocks-area").style.display = "";
    document.getElementById("season-uncapped-pool").style.display = "";
    setStatus(document.getElementById("season-start-status"), "");
  };

  document.getElementById("season-plan-btn").onclick = async () => {
    const status = document.getElementById("season-start-status");
    const year = parseInt(document.getElementById("season-year-input").value, 10);
    setStatus(status, seasonTeamKind === "club" ? "Finding this club's real fixtures + pool..." : "Finding this union's real blocks + widest draft pool...");
    document.getElementById("season-blocks-area").innerHTML = "";
    document.getElementById("season-progress").innerHTML = "";
    document.getElementById("season-report").innerHTML = "";
    document.getElementById("season-live-area").innerHTML = "";
    document.getElementById("season-uncapped-pool").innerHTML = "";
    document.getElementById("season-draft-area").innerHTML = "";
    seasonSessionId = null;
    seasonTeamKindActive = seasonTeamKind;
    try {
      if (seasonTeamKind === "club") {
        const clubCode = clubSel.value;
        seasonNation = clubSel.options[clubSel.selectedIndex].text;
        const squadMode = document.querySelector('input[name="season-squad-mode"]:checked').value;
        if (squadMode === "original") {
          // "Orijinal kadro ile oyna" - no drafting from scratch, but the
          // user's own follow-up is right: AI clubs keep trading all season
          // (`simulate_ai_transfer_market`, started once the season itself
          // starts below) so locking the user's OWN club out of that same
          // summer transfer window just because they skipped drafting was an
          // inconsistency, not an intentional restriction. So: fetch the
          // same transfer window "draft" mode uses, let the user negotiate
          // extra signings on top of the real squad, THEN start the season.
          const window_ = await api(`/api/season/club_transfer_window?club_code=${clubCode}&year=${year}`);
          seasonTransferWindow = window_;
          const extraSignedIds = [];
          const extraSignedLog = [];
          const squadRealNations = window_.pool.map(p => p.real_nation || null);
          setStatus(status, `Found ${seasonNation}'s own real squad for ${year}. Negotiate any extra signings below, then start the season.`);
          const transferInfoBox = document.getElementById("season-uncapped-pool");
          transferInfoBox.innerHTML = renderSeasonTransferWindowInfo(window_)
            + `<p id="season-original-start-area"><button type="button" id="season-original-start-btn">Start season with this squad</button>
               <span class="muted" id="season-original-signed-note"></span></p>`;
          wireCollapsibles(transferInfoBox);
          const refreshSignedNote = () => {
            const note = document.getElementById("season-original-signed-note");
            if (note) note.textContent = extraSignedIds.length ? `${extraSignedIds.length} extra signing(s) added.` : "";
          };
          const quotaContextGetter = () => ({clubCode, league: window_.league, squadRealNations});
          const onNegotiated = (player, salary, extra) => {
            player.salary = salary;
            window_.cap_room -= salary;
            extraSignedIds.push(player.id);
            squadRealNations.push(player.real_nation || null);
            extraSignedLog.push({player_name: player.name, from_club: extra || "free agent", to_club: seasonNation, salary_offer: salary, buy_out_fee: extra ? (window_.buyout_candidates.find(b => b.name === player.name)?.buy_out_fee || 0) : 0});
            const capLine = transferInfoBox.querySelector("p.muted");
            if (capLine && window_.cap) capLine.innerHTML = `${window_.league} salary cap: ${Math.round(window_.cap).toLocaleString()} - your squad's current cap room: ${Math.round(window_.cap_room).toLocaleString()}`;
            refreshSignedNote();
          };
          if (window_._negotiationFreeAgents) {
            wireNegotiationButtons(transferInfoBox, window_._negotiationFreeAgents, {
              capRoomGetter: () => window_.cap_room, quotaContextGetter, onAccepted: (p, s) => onNegotiated(p, s, null),
            });
          }
          if (window_.buyout_candidates && window_.buyout_candidates.length) {
            const buyOutByName = Object.fromEntries(window_.buyout_candidates.map(p => [p.name, p.buy_out_fee]));
            wireNegotiationButtons(transferInfoBox, window_.buyout_candidates, {
              capRoomGetter: () => window_.cap_room, isInContract: true, buyOutByName, quotaContextGetter,
              onAccepted: (p, s) => onNegotiated(p, s, "buy-out"),
            });
          }
          document.getElementById("season-original-start-btn").onclick = async () => {
            const startStatus = document.getElementById("season-original-start-area");
            setStatus(status, "Starting season...");
            try {
              const state = await api("/api/season/start", {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                  team_kind: "club", club_code: clubCode, year, my_team: seasonNation, squad_mode: "original",
                  squad_player_ids: {[seasonNation]: extraSignedIds},
                  transfer_log: extraSignedLog,
                  engine: getSelectedEngine(),
                }),
              });
              seasonSessionId = state.session_id;
              renderSeasonBlocksList(state, clubCode, seasonNation);
              document.getElementById("season-setup-area").style.display = "none";
              document.getElementById("season-blocks-area").style.display = "none";
              document.getElementById("season-uncapped-pool").style.display = "none";
              setStatus(status, `Playing with ${seasonNation}'s own real squad${extraSignedIds.length ? ` + ${extraSignedIds.length} new signing(s)` : ""} - season running below.`);
              handleSeasonSessionState(state);
            } catch (e) {
              showError(status, `Could not start season: ${e.message || e}`);
            }
          };
          document.getElementById("season-setup-area").style.display = "none";
          document.getElementById("season-blocks-area").style.display = "none";
          return;
        }
        const aiSquadMode = document.querySelector('input[name="season-ai-squad-mode"]:checked').value;
        seasonAiSquadMode = aiSquadMode;
        const data = await api("/api/season/start", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({team_kind: "club", club_code: clubCode, year}),
        });
        // Summer transfer window (Phase 1): own squad (with heuristic
        // salary/contract) + every other club's free agents across all 7
        // leagues, merged into one draftable pool, plus AI offers for this
        // club's own in-contract players shown as information the user
        // acts on via which players they keep in their squad.
        const window_ = await api(`/api/season/club_transfer_window?club_code=${clubCode}&year=${year}`);
        const widest = {pool: window_.pool.concat(window_.free_agents)};
        seasonTransferWindow = window_;
        setStatus(status, `${data.blocks.length} real league block found for ${seasonNation} ${year} - draft your squad below (free agents from other leagues included), then start the season.`);
        renderSeasonBlocksList(data, clubCode, seasonNation);
        const transferInfoBox = document.getElementById("season-uncapped-pool");
        transferInfoBox.innerHTML = renderSeasonTransferWindowInfo(window_);
        wireCollapsibles(transferInfoBox);
        renderSeasonDraftArea(widest, clubCode, year);
        // Real foreign-player quota context (`transfers.py`'s
        // `would_exceed_foreign_quota`) - the currently DRAFTED squad's own
        // real nationalities, read fresh on every negotiation attempt (not
        // captured once here) so a quota check always reflects the latest
        // picks, same freshness guarantee the cap panel already has.
        const quotaContextGetter = () => ({
          clubCode, league: window_.league,
          squadRealNations: seasonDraftPoolHandle.getDraftedPlayers().map(p => p.real_nation || null),
        });
        if (window_._negotiationFreeAgents) {
          wireNegotiationButtons(transferInfoBox, window_._negotiationFreeAgents, {
            capRoomGetter: () => window_.cap_room,
            quotaContextGetter,
            onAccepted: (player, salary) => {
              player.salary = salary;
              window_.cap_room -= salary;
              seasonDraftPoolHandle.refreshCapPanel();
            },
          });
        }
        if (window_.buyout_candidates && window_.buyout_candidates.length) {
          const buyOutByName = Object.fromEntries(window_.buyout_candidates.map(p => [p.name, p.buy_out_fee]));
          wireNegotiationButtons(transferInfoBox, window_.buyout_candidates, {
            capRoomGetter: () => window_.cap_room,
            isInContract: true,
            buyOutByName,
            quotaContextGetter,
            onAccepted: (player, salary) => {
              player.salary = salary;
              window_.cap_room -= salary;
              seasonDraftPoolHandle.addPlayerToPool(player);
              window_._acceptedBuyouts = window_._acceptedBuyouts || [];
              window_._acceptedBuyouts.push({player_name: player.name, buy_out_fee: buyOutByName[player.name] || 0, salary_offer: salary});
            },
          });
        }
      } else {
        const nationCode = nationSel.value;
        const data = await api("/api/season/start", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({nation_code: nationCode, year}),
        });
        seasonNation = UNIONS.find(u => u.code === nationCode).name;
        // 13b: drafting uses the WIDEST pool (capped + uncapped/eligible,
        // merged) - a separate lookup from the plain plan/pool above, which
        // stays capped-only for backward compatibility (see webapp.py).
        const widest = await api(`/api/season/widest_pool?nation=${nationCode}&year=${year}`);
        setStatus(status, `${data.blocks.length} real tournament block(s) found for ${nationCode} ${year} - draft your squad below, then start the season.`);
        renderSeasonBlocksList(data, nationCode, seasonNation);
        renderSeasonUncappedPool(data, widest);
        renderSeasonDraftArea(widest, nationCode, year);
      }
      // Once the union/club + year choice has produced a real squad to
      // draft, the earlier setup step (picker) and the block-list/
      // uncapped-pool previews are no longer what the user needs to look
      // at - only "your squad" (the user's own reported feedback: show
      // ONLY the squad-draft area from here on, not every earlier step's
      // leftovers).
      document.getElementById("season-setup-area").style.display = "none";
      document.getElementById("season-blocks-area").style.display = "none";
      document.getElementById("season-uncapped-pool").style.display = "none";
    } catch (e) {
      showError(status, `Could not plan season: ${e.message || e}`);
    }
  };
}

function renderSeasonBlocksList(data, nationCode, nationName) {
  const area = document.getElementById("season-blocks-area");
  // Real bug fix (user-reported): the season itself simulates EVERY real
  // tournament that year (so the shared rankings move for every union,
  // not just this one - see season.py's own docstring), but the list
  // shown to the user must only be the blocks THIS nation actually plays
  // in - showing e.g. "Six Nations 2026" for Argentina (which never has a
  // real fixture there) made it look like Argentina was playing in a
  // competition it has nothing to do with.
  const myBlocks = data.blocks.filter(b => b.team_names.includes(nationName));
  const rows = myBlocks.map(b => {
    const i = data.blocks.indexOf(b);
    const marker = i < data.current_block_index ? "done" : (i === data.current_block_index ? "next" : "");
    return `<li>${logoImgHtml(nationCode, 16)}${b.display_name}${marker ? ` (${marker})` : ""}</li>`;
  }).join("");
  area.innerHTML = `<p class="muted">These are the real blocks ${nationName} actually plays in this
    year - they run automatically, one after another, pausing only for ${nationName}'s own
    matches (every other real competition that year, and every other nation's fixtures within
    these blocks, still auto-sims in the background so rankings/form stay realistic for
    everyone).</p><ol>${rows || `<li class="muted">No real fixtures found for ${nationName} this year.</li>`}</ol>`;
}

// The counter-offer negotiation widget (added after Phase 1 shipped): one
// row per target player, a salary-offer input, and a "Teklif ver" button
// that calls `/api/season/transfer_negotiate` - accepted/rejected/countered
// deterministically server-side (see `transfers.evaluate_salary_offer`/
// `evaluate_buy_out`), the hard salary-cap check included. `onAccepted`
// fires once a deal is struck (logs the transfer + lets the caller fold the
// player into whatever pool/squad it needs to).
function negotiationRowHtml(player, idPrefix) {
  const marketValue = player.salary || 0;
  return `<tr data-player="${encodeURIComponent(player.name)}" data-nation="${encodeURIComponent(player.nation)}" data-market="${marketValue}">
    <td>${player.name}</td><td>${player.natural_position}</td><td>${player.natural_fit}</td>
    <td>${Math.round(marketValue).toLocaleString()}</td>
    <td><input type="number" class="negotiate-offer-input" id="${idPrefix}-offer-${player.id}" value="${Math.round(marketValue)}" style="width:7em"></td>
    <td><button type="button" class="negotiate-btn" data-player-id="${player.id}">Teklif ver</button>
      <span class="muted negotiate-status" id="${idPrefix}-status-${player.id}"></span></td>
  </tr>`;
}

function wireNegotiationButtons(container, players, {capRoomGetter, isInContract = false, buyOutByName = {}, onAccepted, quotaContextGetter}) {
  const byId = Object.fromEntries(players.map(p => [p.id, p]));
  container.querySelectorAll(".negotiate-btn").forEach(btn => {
    btn.onclick = async () => {
      const player = byId[btn.dataset.playerId];
      if (!player) return;
      const input = container.querySelector(`#negotiate-offer-${player.id}, [id$="-offer-${player.id}"]`);
      const status = container.querySelector(`[id$="-status-${player.id}"]`);
      const offerSalary = parseFloat(input.value);
      setStatus(status, "...");
      try {
        const body = {
          player_name: player.name, player_nation: player.nation,
          market_value: player.salary || 0, offer_salary: offerSalary,
          cap_room: capRoomGetter(),
        };
        if (isInContract) {
          body.is_in_contract = true;
          body.buy_out_fee = buyOutByName[player.name] || 0;
        }
        // Real per-league/per-club-country foreign-player quota check
        // (`transfers.py`'s `would_exceed_foreign_quota`) - the backend
        // needs this club's own current squad's real nationalities to
        // count how many foreign slots are already used; omitted entirely
        // (quota simply not checked) wherever this negotiation has no
        // quota context (e.g. a nation's own squad, which never has one).
        if (quotaContextGetter) {
          const ctx = quotaContextGetter();
          if (ctx) {
            body.club_code = ctx.clubCode;
            body.league = ctx.league;
            body.player_real_nation = player.real_nation || null;
            body.squad_real_nations = ctx.squadRealNations;
          }
        }
        const result = await api("/api/season/transfer_negotiate", {
          method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
        });
        if (result.accepted) {
          setStatus(status, `Accepted (${Math.round(offerSalary).toLocaleString()})`);
          onAccepted(player, offerSalary, result);
        } else if (result.counter_offer != null) {
          setStatus(status, `Rejected - counter-offer: ${Math.round(result.counter_offer).toLocaleString()}`);
          input.value = Math.round(result.counter_offer);
        } else {
          showError(status, result.reason || "Rejected");
        }
      } catch (e) {
        showError(status, e.message || String(e));
      }
    };
  });
}

// Summer transfer window (Phase 1, club teams only): cap room + AI offers
// for this club's own in-contract players, shown above the squad draft.
// Free agents are already merged into the draftable pool (see the club
// branch of the "season-plan-btn" handler); this panel adds the
// counter-offer negotiation step on top of the best-fit free agents before
// the user locks their final squad in the TeamBuilder below.
function renderSeasonTransferWindowInfo(window_) {
  const capLine = window_.cap
    ? `<p class="muted">${window_.league} salary cap: ${Math.round(window_.cap).toLocaleString()} - your squad's current cap room: ${Math.round(window_.cap_room).toLocaleString()}</p>`
    : "";
  let faHtml = "";
  if (window_.free_agents && window_.free_agents.length) {
    const top = [...window_.free_agents].sort((a, b) => b.natural_fit - a.natural_fit).slice(0, 25);
    const rows = top.map(p => negotiationRowHtml(p, "fa")).join("");
    faHtml = collapsibleHtml(
      "season-free-agents", `Negotiate a free-agent signing (top ${top.length} by fit, cross-league)`,
      `<p class="muted">The offer is accepted/rejected/countered based on market value - if accepted, the player
        is already in the squad pool, selectable from the squad screen below.</p>
       <table class="stats"><tr><th>Name</th><th>Pos</th><th>Fit</th><th>Market</th><th>Offer</th><th></th></tr>${rows}</table>`,
      false,
    );
    window_._negotiationFreeAgents = top;
  }
  let buyoutHtml = "";
  if (window_.buyout_candidates && window_.buyout_candidates.length) {
    const rows = window_.buyout_candidates.map(p => negotiationRowHtml(p, "bo")).join("");
    buyoutHtml = collapsibleHtml(
      "season-buyout-targets", `Negotiate a buy-out from another club (${window_.buyout_candidates.length} in-contract targets)`,
      `<p class="muted">These players are still under contract - the remaining contract fee (buy-out) is fixed; only the
        new salary offer is negotiated. If accepted, the player is added to the squad pool.</p>
       <table class="stats"><tr><th>Name</th><th>Pos</th><th>Fit</th><th>Market</th><th>Offer</th><th></th></tr>${rows}</table>`,
      false,
    );
  }
  let offersHtml = "";
  if (window_.ai_offers && window_.ai_offers.length) {
    const rows = window_.ai_offers.map(o => `<tr>
      <td>${o.player_name}</td><td>${o.to_club}</td>
      <td>${Math.round(o.salary_offer).toLocaleString()}</td>
      <td>${Math.round(o.buy_out_fee).toLocaleString()}</td>
    </tr>`).join("");
    offersHtml = collapsibleHtml(
      "season-ai-offers", `AI transfer offers for your own players this window (${window_.ai_offers.length})`,
      `<p class="muted">Another club wants to buy out one of your contracted players - leave them out of your
        squad below to accept, or draft them as normal to reject.</p>
       <table class="stats"><tr><th>Player</th><th>Offer from</th><th>Salary offer</th><th>Buy-out fee</th></tr>${rows}</table>`,
      false,
    );
  }
  return capLine + faHtml + buyoutHtml + offersHtml;
}

// Turns the transfer window's own data + what the user actually drafted
// into the plain `transfer_log` entries the backend just stores verbatim
// (see `_season_state_json`'s "Transfers" tab) - a free agent the user
// drafted becomes a "signing" row, an AI offer for a player the user chose
// NOT to keep becomes an "accepted" row (the buy-out going through).
function buildSeasonTransferLog(window_, pool, squadIds) {
  if (!window_) return [];
  const log = [];
  const squadIdSet = new Set(squadIds);
  const freeAgentIds = new Set((window_.free_agents || []).map(p => p.id));
  for (const p of pool) {
    if (freeAgentIds.has(p.id) && squadIdSet.has(p.id)) {
      log.push({player_name: p.name, from_club: "free agent", to_club: seasonNation, salary_offer: p.salary || 0, buy_out_fee: 0});
    }
  }
  const draftedNames = new Set(pool.filter(p => squadIdSet.has(p.id)).map(p => p.name));
  for (const o of (window_.ai_offers || [])) {
    if (!draftedNames.has(o.player_name)) {
      log.push({player_name: o.player_name, from_club: o.from_club, to_club: o.to_club, salary_offer: o.salary_offer, buy_out_fee: o.buy_out_fee});
    }
  }
  for (const b of (window_._acceptedBuyouts || [])) {
    if (draftedNames.has(b.player_name)) {
      log.push({player_name: b.player_name, from_club: "buy-out", to_club: seasonNation, salary_offer: b.salary_offer, buy_out_fee: b.buy_out_fee});
    }
  }
  return log;
}

function uncappedPoolTable(players) {
  const rows = players.map(p => `<tr><td>${p.name}</td><td>${p.natural_position}</td><td>${p.natural_fit}</td><td class="muted">${p.notes}</td></tr>`).join("");
  return `<table><thead><tr><th>Name</th><th>Position</th><th>Fit</th><th>Notes</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderSeasonUncappedPool(data, widest) {
  const uncappedBox = document.getElementById("season-uncapped-pool");
  const cappedNames = new Set(data.pool.map(p => p.name));
  const uncapped = (widest.pool || []).filter(p => !cappedNames.has(p.name));
  if (uncapped.length) {
    uncappedBox.innerHTML = collapsibleHtml(
      "season-uncapped", `Uncapped / eligible players in your widest draft pool (${uncapped.length}) - never capped internationally, drawn from club Wikipedia squads`,
      uncappedPoolTable(uncapped), false,
    );
    wireCollapsibles(uncappedBox);
  } else {
    uncappedBox.innerHTML = "";
  }
}

// Drafting my_team's own matchday-23 from the widest pool: a normal
// `TeamBuilder` in `fixedPool` mode (same pattern Draft mode's
// finalize-build step uses, see `panel-draft-human_builder` there) - once
// all 15 starting slots + any bench picks are filled, "Start season" reads
// the builder's own `slots`/`bench` directly (no "Save team" call needed -
// squads mode just wants the pool of ids, not one locked lineup) and kicks
// off the real interactive season.
function renderSeasonDraftArea(planData, nationCode, year) {
  const area = document.getElementById("season-draft-area");
  area.innerHTML = `
    <h3>${logoImgHtml(nationCode, 26)}Draft ${seasonNation}'s matchday-23 (${planData.pool.length} players available)</h3>
    <p class="muted">Pick all 15 starters, then optionally up to 8 bench players - this whole
      squad becomes the pool a fresh best-fit XV is auto-drafted from before every one of
      ${seasonNation}'s matches this season (same "squad, not one fixed XV" mode Tournament
      mode's squads use), so pick broadly, not just one ideal matchday.</p>
    <div class="row" id="season-dream-team-area"></div>
    <div id="season-cap-panel"></div>
    <div id="panel-season_builder"></div>
    <div class="row">
      <button id="season-confirm-draft-btn">Start season with this squad</button>
      <span class="muted" id="season-draft-status"></span>
    </div>`;
  // Live cap/budget tracker + per-player depth chart (requested after
  // Phase 1 shipped): recomputed from whichever players are CURRENTLY in
  // `seasonBuilder.slots`/`.bench` - not a static number taken once at
  // window-open time - so it stays correct as the user actually drafts/
  // swaps players in the builder below, not just after a negotiation.
  const capPanel = document.getElementById("season-cap-panel");
  // Shared with the negotiation widget below (`seasonDraftPoolHandle`) so a
  // foreign-quota check can see the SAME "currently drafted" squad this
  // panel itself renders, not a stale snapshot from when the window opened.
  function getDraftedPlayers() {
    const poolById = Object.fromEntries(planData.pool.map(p => [p.id, p]));
    const draftedIds = seasonBuilder
      ? Array.from(new Set([...Object.values(seasonBuilder.slots), ...Array.from(seasonBuilder.bench)]))
      : [];
    return draftedIds.map(id => poolById[id]).filter(Boolean);
  }
  function updateCapPanel() {
    if (seasonTeamKindActive !== "club" || !seasonTransferWindow || !capPanel) {
      if (capPanel) capPanel.innerHTML = "";
      return;
    }
    const drafted = getDraftedPlayers();
    // Premiership-only "Marquee Player" mechanic (real PRL rule - exactly
    // one squad player's salary is excluded from the cap entirely).
    const isPremiership = seasonTransferWindow.league === "premiership";
    const marqueePlayer = isPremiership ? drafted.find(p => p.is_marquee) : null;
    const totalSalary = drafted.reduce((sum, p) => sum + (p === marqueePlayer ? 0 : (p.salary || 0)), 0);
    const cap = seasonTransferWindow.cap || 0;
    const remaining = cap - totalSalary;
    // Real foreign-player quota (`transfers.py`'s `FOREIGN_LIMIT_BY_HOME_FLAG`),
    // shown live the same way the salary cap already is - `null` for a
    // club/league with no implemented quota (e.g. Premiership, JRLO).
    const fq = seasonTransferWindow.foreign_quota;
    const foreignCount = fq ? drafted.filter(p => p.real_nation && p.real_nation !== fq.home_flag).length : 0;
    const rows = [...drafted].sort((a, b) => (b.salary || 0) - (a.salary || 0)).map(p => {
      const marqueeCell = isPremiership
        ? `<td><label class="muted"><input type="radio" name="season-marquee-radio" value="${p.id}" ${p.is_marquee ? "checked" : ""}> Marquee</label></td>`
        : "";
      return `<tr><td>${p.name}</td><td>${p.natural_position}</td><td>${Math.round(p.salary || 0).toLocaleString()}${p === marqueePlayer ? " <span class=\"muted\">(cap-exempt)</span>" : ""}</td>${marqueeCell}</tr>`;
    }).join("");
    capPanel.innerHTML = collapsibleHtml(
      "season-cap-panel-box",
      `${seasonTransferWindow.league} cap: ${Math.round(totalSalary).toLocaleString()} / ${Math.round(cap).toLocaleString()} used`
      + (remaining < 0 ? ` - <strong style="color:#c0392b">${Math.round(-remaining).toLocaleString()} OVER CAP</strong>` : ` - ${Math.round(remaining).toLocaleString()} remaining`)
      + (isPremiership ? ` - <span class="muted">pick one Marquee Player to exempt their salary from the cap</span>` : "")
      + (fq ? ` - foreign players: ${foreignCount}${foreignCount >= fq.limit ? ` <strong style="color:#c0392b">/ ${fq.limit} (quota full)</strong>` : ` / ${fq.limit}`}` : ""),
      `<table class="stats"><tr><th>Player</th><th>Position</th><th>Salary</th>${isPremiership ? "<th>Marquee</th>" : ""}</tr>${rows || `<tr><td colspan=${isPremiership ? 4 : 3} class="muted">No players drafted yet.</td></tr>`}</table>`,
      true,
    );
    wireCollapsibles(capPanel);
    if (isPremiership) {
      capPanel.querySelectorAll('input[name="season-marquee-radio"]').forEach(input => {
        input.onchange = async () => {
          const chosenId = Number(input.value);
          drafted.forEach(p => { p.is_marquee = (p.id === chosenId); });
          api("/api/season/set_marquee", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({player_id: chosenId, is_marquee: true}),
          }).catch(() => {});
          updateCapPanel();
        };
      });
    }
  }
  const buildSeasonBuilder = () => {
    seasonBuilder = new TeamBuilder("season_builder", {
      title: `${seasonNation} - your squad (${planData.pool.length} available)`, fixedName: seasonNation, fixedPool: planData.pool,
    });
    // TeamBuilder re-invokes its OWN `render()` on every slot/bench pick
    // (see `TeamBuilder.render`) - wrapping it here (instance property
    // shadows the prototype method `this` still resolves to) is how the
    // cap panel stays live without needing a separate onChange hook.
    const originalRender = seasonBuilder.render.bind(seasonBuilder);
    seasonBuilder.render = () => { originalRender(); updateCapPanel(); };
    updateCapPanel();
  };
  buildSeasonBuilder();
  // Exposed so a counter-offer negotiation accepted AFTER this squad panel
  // already rendered (e.g. a buy-out target, who isn't part of the
  // original draftable pool) can still be folded in - same
  // rebuild-on-add pattern the Dream Team "Add" button below already uses.
  seasonDraftPoolHandle = {
    addPlayerToPool: (player) => {
      planData.pool = mergeUniquePlayers(planData.pool, [player]);
      document.getElementById("panel-season_builder").innerHTML = "";
      buildSeasonBuilder();
    },
    refreshCapPanel: updateCapPanel,
    getDraftedPlayers,
  };

  // World Rugby Dream Team - optional mix-in, purely to widen who's
  // available to draft (never changes which real tournaments this nation
  // actually plays) - rebuilds the squad panel from scratch on add, same
  // as picking a different union resets a normal TeamBuilder's pool.
  const dtArea = document.getElementById("season-dream-team-area");
  dtArea.innerHTML = `<label class="muted">Mix in the World Rugby Dream Team: <select id="season-dt-year"></select></label>
    <button id="season-dt-add" type="button">Add</button>
    <span class="muted" id="season-dt-status"></span>`;
  const dtYearSel = document.getElementById("season-dt-year");
  const dtStatus = document.getElementById("season-dt-status");
  api("/api/dream_team/years").then(res => {
    dtYearSel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
  });
  document.getElementById("season-dt-add").onclick = async () => {
    setStatus(dtStatus, "loading...");
    try {
      const players = await api(`/api/dream_team/${dtYearSel.value}`);
      planData.pool = mergeUniquePlayers(planData.pool, players);
      document.getElementById("panel-season_builder").innerHTML = "";
      buildSeasonBuilder();
      setStatus(dtStatus, `Added - ${planData.pool.length} players now available.`);
    } catch (e) {
      showError(dtStatus, "Error: " + e.message);
    }
  };

  document.getElementById("season-confirm-draft-btn").onclick = async () => {
    const status = document.getElementById("season-draft-status");
    const filled = Object.keys(seasonBuilder.slots).length;
    if (filled < POSITIONS.length) {
      showError(status, `Fill all ${POSITIONS.length} starting positions first (${filled}/${POSITIONS.length} so far).`);
      return;
    }
    const squadIds = Array.from(new Set([...Object.values(seasonBuilder.slots), ...Array.from(seasonBuilder.bench)]));
    setStatus(status, "Starting season...");
    try {
      const body = seasonTeamKindActive === "club" ? {
        team_kind: "club", club_code: nationCode, year, my_team: seasonNation,
        squad_player_ids: {[seasonNation]: squadIds},
        transfer_log: buildSeasonTransferLog(seasonTransferWindow, planData.pool, squadIds),
        squad_mode: "draft", ai_squad_mode: seasonAiSquadMode,
      } : {
        nation_code: nationCode, year, my_team: seasonNation,
        squad_player_ids: {[seasonNation]: squadIds},
      };
      body.engine = getSelectedEngine();
      const state = await api("/api/season/start", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      });
      seasonSessionId = state.session_id;
      setStatus(status, "");
      area.innerHTML = `<p class="muted">Squad locked in (${squadIds.length} players) - season running below.</p>`;
      handleSeasonSessionState(state);
    } catch (e) {
      showError(status, `Could not start season: ${e.message || e}`);
    }
  };
}

// Mirrors `handleTournamentSessionState` exactly, for a season session
// instead of a single tournament: paused -> my_team's live match (via the
// unchanged `renderLiveMatchState`/live-match endpoints); finished -> the
// final block's report; error -> show it. "Continue season" (after my_team's
// match ends) calls `/api/season/<id>/resume`, which auto-advances the
// background thread - possibly straight into the NEXT block with no pause
// at all - until the next my_team fixture pauses it again or the season ends.
function handleSeasonSessionState(state) {
  const liveArea = document.getElementById("season-live-area");
  const progressBox = document.getElementById("season-progress");
  const reportBox = document.getElementById("season-report");
  const status = document.getElementById("season-start-status");

  let html = "";
  if (state.progress && state.progress.stage) {
    html += `<h4>Current block stage: ${state.progress.stage}</h4>`;
  }
  const tabs = [];
  if (state.team_form && state.team_form.length) {
    tabs.push({id: "form", label: "Team form", bodyHtml: teamFormTable(state.team_form)});
  }
  if (state.progress && state.progress.standings) {
    tabs.push({id: "standings", label: "Standings", bodyHtml: standingsTable(state.progress.standings)});
  }
  if (state.progress && state.progress.pools) {
    const poolsHtml = Object.entries(state.progress.pools).map(([name, rows]) =>
      `<p class="muted">${name}:</p>${standingsTable(rows)}`).join("");
    tabs.push({id: "pools", label: "Pool standings", bodyHtml: poolsHtml});
  }
  if (state.results_so_far && state.results_so_far.length) {
    const rows = state.results_so_far.map(m => `<tr><td>${m.home}</td><td>${matchLink(m)}</td><td>${m.away}</td></tr>`).join("");
    tabs.push({
      id: "results", label: `Results so far (${state.results_so_far.length})`,
      bodyHtml: `<table class="stats"><tr><th>Home</th><th>Score</th><th>Away</th></tr>${rows}</table>`,
    });
  }
  if (state.injury_report && state.injury_report.length) {
    tabs.push({id: "injuries", label: `Injury report (${state.injury_report.length})`, bodyHtml: injuryReportTable(state.injury_report)});
  }
  if (state.card_report && state.card_report.length) {
    tabs.push({id: "cards", label: `Card report (${state.card_report.length})`, bodyHtml: cardReportTable(state.card_report)});
  }
  // Real user-requested feature: revisit any already-finished block's own
  // full report (standings/stats/Team of the Tournament/etc.) while the
  // season keeps going, not just whatever's currently in progress.
  if (state.block_history && state.block_history.length) {
    const rows = state.block_history.map(b =>
      `<button class="season-block-link" data-season-id="${state.session_id}" data-block-index="${b.index}">${b.display_name}</button>`
    ).join(" ");
    tabs.push({
      id: "past-blocks", label: `Past tournaments (${state.block_history.length})`,
      bodyHtml: `<div class="row">${rows}</div><div id="season-block-report-detail"></div>`,
    });
  }
  if (state.transfer_log && state.transfer_log.length) {
    const rows = state.transfer_log.map(t => `<tr>
      <td>${t.player_name}</td><td>${t.from_club}</td><td>${t.to_club}</td>
      <td>${t.salary_offer ? Math.round(t.salary_offer).toLocaleString() : ""}</td>
      <td>${t.buy_out_fee ? Math.round(t.buy_out_fee).toLocaleString() : "-"}</td>
    </tr>`).join("");
    tabs.push({
      id: "transfers", label: `Transfers (${state.transfer_log.length})`,
      bodyHtml: `<table class="stats"><tr><th>Player</th><th>From</th><th>To</th><th>Salary</th><th>Buy-out</th></tr>${rows}</table>`,
    });
  }
  html += tabGroupHtml("season-sidebar", tabs);
  progressBox.innerHTML = html;
  wireTabGroups(progressBox);
  // Same fix as Tournament mode's own sidebar (`app_tournament.js`'s
  // `renderTournamentProgress`) - `showMatchDetail(matchId, "season-progress")`
  // used to render the full match report INLINE, replacing this whole
  // sidebar's tabs with it (worse here than Tournament's own bug, since
  // `season-progress` IS the entire `.wide-split-side` container, not just
  // a slot below the tabs) - opens as a modal instead.
  progressBox.querySelectorAll(".match-link").forEach(btn => {
    btn.onclick = () => showMatchDetailModal(btn.dataset.matchId);
  });
  progressBox.querySelectorAll(".season-block-link").forEach(btn => {
    btn.onclick = async () => {
      const detail = document.getElementById("season-block-report-detail");
      detail.innerHTML = `<p class="muted">Loading...</p>`;
      try {
        const report = await api(`/api/season/${btn.dataset.seasonId}/block/${btn.dataset.blockIndex}`);
        // Deliberately NOT `renderTournamentReport` here - that function
        // targets a fixed, global "tournament-report" element id (shared
        // with Tournament mode's own screen), which would silently write
        // into the wrong (possibly hidden) element if both happen to
        // exist in the DOM at once. A smaller, self-contained summary
        // instead, reusing the same generic table/pitch helpers.
        let html = `<h3>${report.name}</h3>`;
        // Round-robin blocks (Six Nations, Rugby Championship, ...) have no
        // `report.champion` field at all - fall back to the table-topper,
        // same as `renderTournamentReport` does.
        const blockFallbackWinner = !report.champion && report.standings && report.standings.length
          ? report.standings[0].team : null;
        const blockWinner = report.champion || blockFallbackWinner;
        if (blockWinner) {
          const blockLabel = report.champion ? "Champion" : "Winner";
          html += `<div class="champion-banner">${logoImgHtml(blockWinner, 40)}<span>${blockLabel}: <strong>${blockWinner}</strong></span></div>`;
        }
        if (report.standings) html += standingsTable(report.standings);
        if (report.team_of_tournament && report.team_of_tournament.length) {
          html += `<h4>Team of the Tournament</h4>${teamOfTournamentPitchHtml(report.team_of_tournament, `season-block-${btn.dataset.blockIndex}`)}`;
        }
        detail.innerHTML = html;
      } catch (e) {
        detail.innerHTML = `<p class="muted">Could not load this block's report: ${e.message || e}</p>`;
      }
    };
  });

  if (state.status === "error") {
    showError(status, "Error: " + state.error);
    return;
  }
  if (state.status === "finished") {
    setStatus(status, "Season complete.");
    liveArea.innerHTML = "";
    if (state.latest_block_report) {
      reportBox.innerHTML = `<h3>Final block: ${state.latest_block_report.name}</h3><div id="tournament-report"></div>`;
      renderTournamentReport(state.latest_block_report); // reuses tournament mode's own final-report renderer
    }
    // Team/Player of the Season - the same real "best average performance
    // per slot" pick Tournament mode makes per tournament, here fed every
    // match across the WHOLE chained season (every block), not just the
    // last one.
    let awardsHtml = "";
    if (state.player_of_season) {
      const p = state.player_of_season;
      awardsHtml += `<p><strong>Player of the Season:</strong> ${logoImgHtml(p.team, 20)}${p.name} ` +
        `(${p.team}, ${p.position || ""}) - avg performance ${p.average_performance} over ${p.matches_started} starts</p>`;
    }
    if (state.team_of_season && state.team_of_season.length) {
      const totHtml = teamOfTournamentPitchHtml(state.team_of_season, "season-tos")
        + playerTournamentStatsTable(state.team_of_season, true);
      awardsHtml += collapsibleHtml("season-team-of-season", "Team of the Season", totHtml, true);
    }
    if (state.top_performers_rating && state.top_performers_rating.length) {
      // Same real per-match 1-10 rating average as Tournament mode's own
      // "Top performers (match rating)" tab, here across the whole chained
      // season - see `playerRatingStatsTable`'s own comment.
      const ratingHtml = `<p class="muted">Real per-match 1-10 rating average across the whole season -
        only counts matches that actually produced a rating (Old Engine matches today).</p>
        ${playerRatingStatsTable(state.top_performers_rating)}`;
      awardsHtml += collapsibleHtml("season-top-performers-rating", "Top performers (match rating)", ratingHtml, false);
    }
    if (awardsHtml) {
      const awardsBox = document.createElement("div");
      awardsBox.innerHTML = awardsHtml;
      reportBox.appendChild(awardsBox);
      wireCollapsibles(awardsBox);
    }
    return;
  }
  // Phase 2: mid-season "medical joker" window - pauses once per club
  // season (see `transfers.MID_SEASON_WINDOW_MONTH_BY_LEAGUE`), same
  // counter-offer negotiation widget as the summer window's free-agent
  // panel, scoped to free agents only (the real rule this mechanic is
  // modelled on - an emergency injury-cover signing, not a market buy-out).
  if (state.status === "transfer_window") {
    const tw = state.transfer_window;
    setStatus(status, "Medical joker window - sign an injury-cover replacement or skip.");
    const top = [...tw.candidates].sort((a, b) => b.natural_fit - a.natural_fit).slice(0, 25);
    const rows = top.map(p => negotiationRowHtml(p, "mj")).join("");
    liveArea.innerHTML = `
      <h3>Medical joker window (${tw.league})</h3>
      <p class="muted">Cap room: ${Math.round(tw.cap_room).toLocaleString()} - negotiate a free-agent
        injury-cover signing, or skip this window entirely.</p>
      <table class="stats"><tr><th>Name</th><th>Pos</th><th>Fit</th><th>Market</th><th>Offer</th><th></th></tr>${rows}</table>
      <div class="row"><button id="season-joker-skip-btn" type="button">Skip window</button></div>`;
    wireNegotiationButtons(liveArea, top, {
      capRoomGetter: () => tw.cap_room,
      quotaContextGetter: () => tw.club_code ? ({clubCode: tw.club_code, league: tw.league, squadRealNations: tw.squad_real_nations || []}) : null,
      onAccepted: async (player, salary) => {
        setStatus(status, "signing...");
        try {
          const next = await api(`/api/season/${state.session_id}/transfer_window/resolve`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({player_name: player.name, salary_offer: salary}),
          });
          handleSeasonSessionState(next);
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      },
    });
    document.getElementById("season-joker-skip-btn").onclick = async () => {
      setStatus(status, "skipping...");
      try {
        const next = await api(`/api/season/${state.session_id}/transfer_window/resolve`, {
          method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({}),
        });
        handleSeasonSessionState(next);
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
    return;
  }
  // paused: it's my_team's own fixture - play it out live, exactly like
  // Tournament mode's my_team fixtures.
  const mySide = seasonNation === state.home ? "home" : seasonNation === state.away ? "away" : null;
  setStatus(status, `Your match: ${state.home} v ${state.away} - play it out below.`);
  const currentBlock = state.blocks && state.blocks[state.current_block_index];
  // `block.key` is the right lookup key as-is for "real" (six_nations, ...)
  // and "real_club" (premiership, ...) blocks, but for "historical_world_cup"
  // blocks it's just the RWC year (e.g. "2023"), not a logo code - map that
  // one case explicitly (same simplification Classic Matches' own
  // `CLASSIC_GENERIC_LOGO_CODE_BY_TOURNAMENT` already uses: one generic
  // World Cup emblem, not per-year).
  const competitionKey = !currentBlock ? undefined
    : currentBlock.kind === "historical_world_cup" ? "world_cup"
    : currentBlock.key;
  // Phase 2 of the global engine switch: same branch as Tournament mode's
  // `handleTournamentSessionState` - `pause_hook` (api_season.py) already
  // started this fixture on whichever engine the header toggle chose.
  if (state.live_match && state.live_match.engine === "spatial") {
    const continueSeason = (data) => {
      liveArea.innerHTML = `
        <h3>Full time</h3>
        <p>${data.state.home_name} <strong>${data.state.score_home} - ${data.state.score_away}</strong> ${data.state.away_name}</p>
        <p class="muted">Spatial-engine matches don't have a full box-score report yet - only the final
          score counts toward the season.</p>
        <div class="row"><button id="season-continue-btn">Continue season</button></div>`;
      document.getElementById("season-continue-btn").onclick = async () => {
        setStatus(status, "continuing season...");
        try {
          const next = await api(`/api/season/${state.session_id}/resume`, {method: "POST"});
          handleSeasonSessionState(next);
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      };
    };
    resumeSpatialControlledSession(state.live_match, {
      mountId: "season-live-area", idPrefix: "spatial-controlled-season", onFinished: continueSeason,
      competitionKey,
    });
    return;
  }
  renderLiveMatchState(state.live_match, (finishedState) => {
    // Same fix as Tournament mode's "Continue tournament" button - insert
    // at the top of the finished report, not after its (potentially long)
    // event list (user: "Continue season kısımları altta kalıyor").
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `<button id="season-continue-btn">Continue season</button>`;
    liveArea.insertBefore(row, liveArea.firstChild);
    document.getElementById("season-continue-btn").onclick = async () => {
      setStatus(status, "continuing season...");
      try {
        const next = await api(`/api/season/${state.session_id}/resume`, {method: "POST"});
        handleSeasonSessionState(next);
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  }, "season-live-area", mySide, "season-live-area", undefined, competitionKey);
}

