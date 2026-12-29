// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Draft mode =====================
// Pool setup -> coin flip -> alternating picks -> 3-round protect/poach ->
// hand off into the normal TeamBuilder (human side) + auto-draft (AI side).
// All rugby logic (ratings, auto-draft, match sim) stays server-side -
// this is rendering + wiring only, same philosophy as the rest of the UI.
let draftSessionId = null;
let draftShowFitRatings = false; // toggle: show each player's natural-position fit rating while drafting/protecting
let draftPoolPlayers = []; // [{code, players}] chosen so far, just for the running count
let draftHumanBuilder = null;
let draftAiTeamId = null;
let draftAiTeamName = "AI";
let draftSortDir = "desc"; // shared by the remaining-pool list and the protect/poach selects

async function refreshDraftDepthChart(area) {
  if (!draftSessionId || !area) return;
  try {
    const res = await api(`/api/draft/${draftSessionId}/depth_chart`);
    area.innerHTML = draftDepthChartHtml(res.depth_chart);
  } catch (e) {
    area.innerHTML = `<p class="muted">Could not load depth chart: ${e.message}</p>`;
  }
}

// A "tactics board" style sidebar: one slot per real position, top 3
// drafted-so-far candidates ranked by their rating AT that position (not
// just natural_fit) - a preview of who'd play where if the lineup had to
// be locked in right now, not an actual assignment (draft mode deliberately
// doesn't assign positions during the draft - see README).
function draftDepthChartHtml(chart) {
  const rows = POSITIONS.map(pos => {
    const entries = chart[pos] || [];
    const cells = entries.length
      ? entries.map(p => `<div class="depth-entry">${p.name} <span class="fit">${p.fit.toFixed(1)}</span></div>`).join("")
      : `<div class="muted depth-entry">(none yet)</div>`;
    return `<div class="slot depth-slot"><span class="pos">${pos}</span>${cells}</div>`;
  }).join("");
  return `<div class="pitch depth-chart">${rows}</div>`;
}

async function enterDraftMode() {
  navTo("screen-draft-pool", "Draft mode", () => { showScreen("screen-draft-pool"); renderActiveEngineNote(); });
  randomizeBackground();
  renderDraftPoolScreen();
}

function renderDraftPoolScreen() {
  // Union + season picker: each "Add" click appends one {code, season} pair
  // to `chosenUnionSquads` - deliberately NOT a toggle-button Set keyed by
  // code alone, since that made it impossible to add e.g. "Ireland 2026"
  // AND "Ireland 2025" at once (one global season for every chosen union).
  // Same add-one-at-a-time flow as the historical-squad picker right below
  // it, for the same reason: a season is part of the selection, not a
  // single setting for the whole screen.
  const unionArea = document.getElementById("draft-union-area");
  const unionListBox = document.getElementById("draft-union-list");
  unionArea.innerHTML = `
    <span id="draft-union-logo">${logoImgHtml(null, 28)}</span>
    <select id="draft-union-code">${UNIONS.map(u => `<option value="${u.code}">${u.code} - ${u.name}</option>`).join("")}</select>
    ${seasonSelectHtml("draft-union-season")}
    <button id="draft-union-random" type="button">Random</button>
    <button id="draft-union-add">Add this union's pool</button>`;
  const unionCodeSel = document.getElementById("draft-union-code");
  const unionSeasonSel = document.getElementById("draft-union-season");
  const unionLogo = document.getElementById("draft-union-logo");
  const updateUnionLogo = () => { unionLogo.innerHTML = logoImgHtml(unionCodeSel.value, 28); };
  unionCodeSel.onchange = updateUnionLogo;
  updateUnionLogo();
  document.getElementById("draft-union-random").onclick = () => {
    unionCodeSel.selectedIndex = Math.floor(Math.random() * unionCodeSel.options.length);
    unionSeasonSel.selectedIndex = Math.floor(Math.random() * unionSeasonSel.options.length);
    updateUnionLogo();
  };
  const chosenUnionSquads = []; // [{code, season}]
  const chosenHistorical = []; // [{competition, year, team}]
  const status = document.getElementById("draft-pool-status");
  const updateStatus = () => {
    setStatus(status, `${chosenUnionSquads.length} union+season pick(s) + ${chosenClubSquads.length} club+season pick(s) + ${chosenHistorical.length} historical squad(s) selected so far.`);
  };
  const renderUnionList = () => {
    unionListBox.innerHTML = chosenUnionSquads.length
      ? "Added: " + chosenUnionSquads.map(u => `${logoImgHtml(u.code, 16)}${u.code} ${u.season}`).join(", ")
      : "";
  };
  document.getElementById("draft-union-add").onclick = () => {
    chosenUnionSquads.push({code: unionCodeSel.value, season: unionSeasonSel.value});
    renderUnionList();
    updateStatus();
  };

  // Club picker - same add-one-at-a-time flow as the union picker above,
  // feeding a separate `chosenClubSquads` list (`/api/draft/start`'s
  // `club_squads`) so a fantasy draft pool can mix national AND club
  // squads together, not just unions.
  const clubArea = document.getElementById("draft-club-area");
  const clubListBox = document.getElementById("draft-club-list");
  clubArea.innerHTML = `
    <span id="draft-club-logo">${logoImgHtml(null, 28)}</span>
    <select id="draft-club-league"></select>
    <select id="draft-club-code"></select>
    <span id="draft-club-season-holder"></span>
    <button id="draft-club-random" type="button">Random</button>
    <button id="draft-club-add">Add this club's pool</button>`;
  const draftClubLeagueSel = document.getElementById("draft-club-league");
  const draftClubCodeSel = document.getElementById("draft-club-code");
  const draftClubSeasonHolder = document.getElementById("draft-club-season-holder");
  const draftClubLogo = document.getElementById("draft-club-logo");
  const updateDraftClubLogo = () => { draftClubLogo.innerHTML = logoImgHtml(draftClubCodeSel.value, 28); };
  // Each club can have its own real-data-coverage span (`validSeasonsForClub`,
  // app_core.js), so the season `<select>` is fully rebuilt whenever the
  // chosen CLUB changes, not just when the league changes - same fix as
  // `TeamBuilder`'s/`AutoDraftSidePanel`'s own "by club" modes.
  const refreshDraftClubSeasons = () => {
    draftClubSeasonHolder.innerHTML = clubSeasonSelectHtml("draft-club-season", draftClubCodeSel.value);
  };
  const refreshDraftClubsForLeague = () => {
    const league = CLUB_LEAGUES.find(l => l.key === draftClubLeagueSel.value);
    const clubs = league ? league.clubs : [];
    draftClubCodeSel.innerHTML = clubs.map(c => `<option value="${c.code}">${c.name}</option>`).join("");
    updateDraftClubLogo();
    refreshDraftClubSeasons();
  };
  if (CLUB_LEAGUES.length) {
    draftClubLeagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
    refreshDraftClubsForLeague();
  }
  draftClubLeagueSel.onchange = refreshDraftClubsForLeague;
  draftClubCodeSel.onchange = () => { updateDraftClubLogo(); refreshDraftClubSeasons(); };
  const chosenClubSquads = []; // [{code, season}]
  document.getElementById("draft-club-random").onclick = () => {
    draftClubLeagueSel.selectedIndex = Math.floor(Math.random() * draftClubLeagueSel.options.length);
    refreshDraftClubsForLeague();
    draftClubCodeSel.selectedIndex = Math.floor(Math.random() * draftClubCodeSel.options.length);
    updateDraftClubLogo();
    refreshDraftClubSeasons();
    const seasonSel = document.getElementById("draft-club-season");
    seasonSel.selectedIndex = Math.floor(Math.random() * seasonSel.options.length);
  };
  const renderClubList = () => {
    clubListBox.innerHTML = chosenClubSquads.length
      ? "Added: " + chosenClubSquads.map(c => `${logoImgHtml(c.code, 16)}${c.code} ${c.season}`).join(", ")
      : "";
  };
  document.getElementById("draft-club-add").onclick = () => {
    if (!draftClubCodeSel.value) return;
    chosenClubSquads.push({code: draftClubCodeSel.value, season: document.getElementById("draft-club-season").value});
    renderClubList();
    updateStatus();
  };

  // Historical-squad picker - same data flow as TeamBuilder's "Historical
  // squad" mode (compSel -> yearSel -> teamSel -> "Add this squad"), just
  // collecting selections into `chosenHistorical` instead of one team's pool.
  const histArea = document.getElementById("draft-historical-area");
  const histListBox = document.getElementById("draft-historical-list");
  histArea.innerHTML = `
    <select id="draft-hist-comp">
      <option value="rwc">Rugby World Cup (1995-2023)</option>
      <option value="sn">Six Nations Championship (2000-2021)</option>
      <option value="rc">Rugby Championship / Tri Nations (1996-2025)</option>
    </select>
    <select id="draft-hist-year"></select>
    <select id="draft-hist-team"><option>(load a year first)</option></select>
    <button id="draft-hist-add">Add this squad</button>
    <span class="muted" id="draft-hist-status"></span>`;
  const compSel = document.getElementById("draft-hist-comp");
  const yearSel = document.getElementById("draft-hist-year");
  const teamSel = document.getElementById("draft-hist-team");
  const histStatus = document.getElementById("draft-hist-status");
  let yearData = null;
  const renderHistList = () => {
    histListBox.textContent = chosenHistorical.length
      ? "Historical squads added: " + chosenHistorical.map(h => `${h.team} (${h.competition.toUpperCase()} ${h.year})`).join(", ")
      : "";
  };
  const loadYears = async () => {
    const res = await api(`${HISTORICAL_COMPETITION_API_PATHS[compSel.value]}/years`);
    yearSel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
    await loadYearData();
  };
  const loadYearData = async () => {
    const year = yearSel.value;
    setStatus(histStatus, "loading real squads...");
    const res = await api(`${HISTORICAL_COMPETITION_API_PATHS[compSel.value]}/${year}`);
    yearData = res;
    const teamNames = Object.keys(res.squads).sort();
    teamSel.innerHTML = teamNames.map(n => `<option value="${n}">${n}</option>`).join("");
    setStatus(histStatus, `${teamNames.length} teams loaded for ${year}.`);
  };
  compSel.onchange = loadYears;
  yearSel.onchange = loadYearData;
  document.getElementById("draft-hist-add").onclick = () => {
    if (!yearData) return;
    chosenHistorical.push({competition: compSel.value, year: parseInt(yearSel.value, 10), team: teamSel.value});
    renderHistList();
    updateStatus();
  };
  loadYears();

  // World Rugby Dream Team of the Year - mixed into the shared draft pool
  // only, same as a historical squad above (never a Tournament/Season
  // mode option - see `dream_team.py`'s own module docstring).
  const dtArea = document.getElementById("draft-dream-team-area");
  const chosenDreamTeamYears = new Set();
  dtArea.innerHTML = `<select id="draft-dt-year"></select><button id="draft-dt-add">Add this edition</button>
    <span class="muted" id="draft-dt-status"></span>`;
  const dtYearSel = document.getElementById("draft-dt-year");
  const dtStatus = document.getElementById("draft-dt-status");
  api("/api/dream_team/years").then(res => {
    dtYearSel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
  });
  document.getElementById("draft-dt-add").onclick = () => {
    chosenDreamTeamYears.add(parseInt(dtYearSel.value, 10));
    setStatus(dtStatus, `Added: ${Array.from(chosenDreamTeamYears).join(", ")}.`);
  };

  document.getElementById("draft-start-btn").onclick = async () => {
    const startStatus = document.getElementById("draft-start-status");
    const seedRaw = document.getElementById("draft-seed").value;
    const legends = document.getElementById("draft-include-legends").checked;
    if (chosenUnionSquads.length === 0 && chosenClubSquads.length === 0 && !legends && chosenHistorical.length === 0 && chosenDreamTeamYears.size === 0) {
      showError(startStatus, "Add at least one union+season, club+season, a historical squad, Legends, or a Dream Team edition first.");
      return;
    }
    setStatus(startStatus, "building shared pool and flipping a coin...");
    try {
      const data = await api("/api/draft/start", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          union_squads: chosenUnionSquads, club_squads: chosenClubSquads, legends, historical: chosenHistorical,
          dream_team_years: Array.from(chosenDreamTeamYears),
          seed: seedRaw ? parseInt(seedRaw, 10) : null,
        }),
      });
      draftSessionId = data.session_id;
      navTo("screen-draft-coinflip", "Coin flip", () => showScreen("screen-draft-coinflip"));
      renderDraftCoinflip(data);
    } catch (e) {
      showError(startStatus, "Error: " + e.message);
    }
  };
}

function renderDraftCoinflip(state) {
  const area = document.getElementById("draft-coinflip-area");
  const winner = state.first_picker === "human" ? "You" : "The AI";
  area.innerHTML = `
    <p>${state.remaining_pool.length} players in the shared pool.</p>
    <p><strong>${winner} won the coin flip and picks first.</strong></p>
    <button id="draft-to-picking">Start drafting</button>`;
  document.getElementById("draft-to-picking").onclick = () => {
    navTo("screen-draft-picking", "Draft", () => showScreen("screen-draft-picking"));
    renderDraftPicking(state);
  };
}

function renderDraftPicking(state) {
  const area = document.getElementById("draft-picking-area");
  if (state.phase !== "drafting") {
    area.innerHTML = `<p>Draft complete - moving to the protect phase...</p>`;
    navTo("screen-draft-protect", "Protect phase", () => showScreen("screen-draft-protect"));
    renderDraftProtect(state);
    return;
  }
  const turnText = state.turn === "human" ? "Your turn - click a player to draft them." : "AI is picking...";
  const showFit = !!draftShowFitRatings;
  const fitSpan = (p) => showFit ? `<span class="fit">${p.natural_fit.toFixed(1)}</span>` : "";
  const sortedPool = sortPlayersByRating(state.remaining_pool, draftSortDir, "natural_fit");
  area.innerHTML = `
    <div class="row">
      <div style="flex:1">
        <div class="row">
          <div class="muted">You: ${state.human_roster.length}/${state.roster_target} drafted</div>
          <div class="muted">AI: ${state.ai_roster.length}/${state.roster_target} drafted</div>
          <label class="muted"><input type="checkbox" id="draft-show-fit" ${showFit ? "checked" : ""}>
            Show fit rating (natural-position rating)</label>
        </div>
        <p><strong>${turnText}</strong></p>
        <div class="row">${sortToggleHtml("draft-pool-sort")}</div>
        <div class="candidates" id="draft-remaining-list">
          ${sortedPool.map(p => `
            <div class="candidate" data-id="${p.id}">
              <span>${p.name} (${p.nation}${p.era ? ", " + p.era : ""}) - ${p.natural_position}</span>
              ${fitSpan(p)}
            </div>`).join("")}
        </div>
        <div class="row"><strong>Your roster:</strong> ${state.human_roster.map(p => `${p.name}${showFit ? ` (${p.natural_fit.toFixed(1)})` : ""}`).join(", ") || "(none yet)"}</div>
        <div class="row"><strong>AI roster:</strong> ${state.ai_roster.map(p => `${p.name}${showFit ? ` (${p.natural_fit.toFixed(1)})` : ""}`).join(", ") || "(none yet)"}</div>
        <div class="row muted" id="draft-log">${state.log.slice(-5).join("<br>")}</div>
      </div>
      <div style="flex:1">
        <div class="muted">Your depth chart so far (top 3 per position, by rating at that position - a preview, not a lock-in):</div>
        <div id="draft-depth-chart"></div>
      </div>
    </div>`;
  const fitToggle = document.getElementById("draft-show-fit");
  if (fitToggle) {
    fitToggle.onchange = (e) => { draftShowFitRatings = e.target.checked; renderDraftPicking(state); };
  }
  wireSortToggle("draft-pool-sort", () => draftSortDir, (d) => { draftSortDir = d; }, () => renderDraftPicking(state));
  refreshDraftDepthChart(document.getElementById("draft-depth-chart"));
  if (state.turn === "human") {
    area.querySelectorAll(".candidate").forEach(row => {
      row.onclick = async () => {
        try {
          const data = await api(`/api/draft/${draftSessionId}/pick`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({player_id: parseInt(row.dataset.id, 10)}),
          });
          renderDraftPicking(data);
        } catch (e) {
          alert("Could not draft that player: " + e.message);
        }
      };
    });
  } else {
    // It's the AI's turn with nothing pending from the human (this only
    // happens right after the coin flip, if the AI won it) - nudge the
    // server to make the AI's move, then re-render.
    api(`/api/draft/${draftSessionId}/pick`, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({}),
    }).then(renderDraftPicking);
  }
}

function renderDraftProtect(state) {
  const area = document.getElementById("draft-protect-area");
  if (state.phase !== "protect") {
    area.innerHTML = `<p>Protect phase complete - preparing your lineup builder...</p>`;
    finishDraftIntoBuild(state);
    return;
  }
  const showFit = !!draftShowFitRatings;
  const optLabel = (p) => showFit ? `${p.name} (${p.natural_fit.toFixed(1)})` : p.name;
  const protectOptions = sortPlayersByRating(
    state.human_roster.filter(p => !state.protected_human.includes(p.id)), draftSortDir, "natural_fit");
  const poachOptions = sortPlayersByRating(
    state.ai_roster.filter(p => !state.protected_ai.includes(p.id)), draftSortDir, "natural_fit");
  area.innerHTML = `
    <div class="row">
      <div style="flex:1">
        <h3>Round ${state.protect_round + 1} of ${state.protect_rounds_total}</h3>
        <div class="row">
          <label class="muted"><input type="checkbox" id="draft-show-fit" ${showFit ? "checked" : ""}>
            Show fit rating (natural-position rating)</label>
          ${sortToggleHtml("draft-protect-sort")}
        </div>
        <div class="row"><label class="muted">Protect one of your players:
          <select id="draft-protect-select">
            <option value="">(none)</option>
            ${protectOptions.map(p => `<option value="${p.id}">${optLabel(p)}</option>`).join("")}
          </select>
        </label></div>
        <div class="row"><label class="muted">Poach an unprotected AI player (optional):
          <select id="draft-poach-select">
            <option value="">(none)</option>
            ${poachOptions.map(p => `<option value="${p.id}">${optLabel(p)}</option>`).join("")}
          </select>
        </label></div>
        <div class="row">
          <button id="draft-protect-submit">Confirm round</button>
        </div>
        <div class="row muted">${state.log.slice(-6).join("<br>")}</div>
      </div>
      <div style="flex:1">
        <div class="muted">Your depth chart so far (top 3 per position, by rating at that position):</div>
        <div id="draft-depth-chart"></div>
      </div>
    </div>`;
  document.getElementById("draft-show-fit").onchange = (e) => {
    draftShowFitRatings = e.target.checked;
    renderDraftProtect(state);
  };
  wireSortToggle("draft-protect-sort", () => draftSortDir, (d) => { draftSortDir = d; }, () => renderDraftProtect(state));
  refreshDraftDepthChart(document.getElementById("draft-depth-chart"));
  document.getElementById("draft-protect-submit").onclick = async () => {
    const protectVal = document.getElementById("draft-protect-select").value;
    const poachVal = document.getElementById("draft-poach-select").value;
    const data = await api(`/api/draft/${draftSessionId}/protect_round`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        protect_id: protectVal ? parseInt(protectVal, 10) : null,
        poach_id: poachVal ? parseInt(poachVal, 10) : null,
      }),
    });
    renderDraftProtect(data);
  };
}

// Renders the human's own drafted-pool side as either the full
// position-by-position `TeamBuilder` (manage it yourself) or a one-click
// auto-draft (via `/api/team/auto_from_ids`, reusing the exact pool the
// draft/protect phase already produced - `finalized.human_roster` - so
// "auto-play" never hand-picks positions on the human's behalf either,
// same principle as Friendly mode's own `AutoDraftSidePanel`). Called once
// up front AND whenever the "let it play out automatically" toggle changes,
// so switching modes always replaces the panel cleanly.
function renderDraftHumanPanel(humanRoster) {
  const watchOnly = document.getElementById("draft-watch-only-toggle").checked;
  const panel = document.getElementById("panel-draft-human");
  if (!watchOnly) {
    draftHumanBuilder = new TeamBuilder("draft-human", {title: "Your drafted XV", fixedPool: humanRoster});
    updateDraftRunButton();
    return;
  }
  draftHumanBuilder = {teamId: null, name: null};
  panel.innerHTML = `
    <h3>Your drafted XV <span class="muted">(auto-playing)</span></h3>
    <p class="muted" style="margin:4px 0 10px">Auto-drafts your own best XV from the roster you already drafted - no
      position-by-position picking, and it manages its own tactics/substitutions/penalty decisions in the match.</p>
    <div class="row"><button class="draft-auto-go">Auto-draft my XV</button> <span class="muted draft-auto-status"></span></div>`;
  const status = panel.querySelector(".draft-auto-status");
  panel.querySelector(".draft-auto-go").onclick = async () => {
    setStatus(status, "auto-drafting...");
    try {
      const res = await api("/api/team/auto_from_ids", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({name: "Your drafted XV", player_ids: humanRoster.map(p => p.id)}),
      });
      draftHumanBuilder.teamId = res.team_id;
      draftHumanBuilder.name = res.name;
      setStatus(status, res.problems.length ? `Auto-drafted with issues: ${res.problems.join("; ")}` : "Auto-drafted - ready to play.");
      updateDraftRunButton();
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

// Same pattern as Friendly match's `wireFriendlyMonteCarloPanel` - builds
// the "Monte Carlo what-if comparison" controls into a container handed to
// it by the pre-match screen's own "Monte Carlo match" button, instead of a
// permanently-expanded block sitting in `#draft-setup` the whole time.
function wireDraftMonteCarloPanel(container) {
  container.innerHTML = `
    <div class="match-controls">
      <label class="muted">Number of simulations: <input type="number" id="draft-mc-runs" value="100" min="1" max="300" style="width:90px"></label>
      <button id="draft-mc-run">Run Monte Carlo</button>
      <span class="muted" id="draft-mc-status"></span>
    </div>
    <div id="draft-mc-report"></div>`;
  document.getElementById("draft-mc-run").onclick = async () => {
    const status = document.getElementById("draft-mc-status");
    const engine = getSelectedEngine();
    const n = clampMonteCarloRuns(parseInt(document.getElementById("draft-mc-runs").value, 10) || 100, engine);
    setStatus(status, engine === "spatial"
      ? `simulating ${n} matches on the Spatial Engine - this takes noticeably longer (~90s-3min)...`
      : `simulating ${n} matches...`);
    document.getElementById("draft-mc-report").innerHTML = "";
    try {
      const data = await api("/api/match/monte_carlo", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({home_team_id: draftHumanBuilder.teamId, away_team_id: draftAiTeamId, n, engine}),
      });
      const mcBox = document.getElementById("draft-mc-report");
      mcBox.innerHTML = monteCarloReportHtml(data, draftHumanBuilder.name, draftAiTeamName);
      wireCollapsibles(mcBox);
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

async function finishDraftIntoBuild(state) {
  const finalized = await api(`/api/draft/${draftSessionId}/finalize_ai`, {method: "POST"});
  draftAiTeamId = finalized.team_id;
  draftAiTeamName = finalized.name;
  navTo("screen-draft-build", "Build your XV", () => showScreen("screen-draft-build"));
  document.getElementById("draft-watch-only-toggle").checked = false;
  renderDraftHumanPanel(finalized.human_roster);
  document.getElementById("draft-watch-only-toggle").onchange = () => renderDraftHumanPanel(finalized.human_roster);
  document.getElementById("draft-run-match").onclick = async () => {
    const seedRaw = document.getElementById("draft-match-seed").value;
    const seed = seedRaw ? parseInt(seedRaw, 10) : null;
    const status = document.getElementById("draft-run-status");
    // The opponent is always AI-auto-drafted here already. "Watch only"
    // additionally marks the human's OWN drafted side as AI-controlled too
    // (same `allowSubsFor="none"`/empty-`decisionTeams` mechanism Friendly
    // mode's own both-AI case uses) - a pure spectate of both sides.
    const watchOnly = document.getElementById("draft-watch-only-toggle").checked;
    setStatus(status, "simulating...");
    try {
      document.getElementById("draft-report").innerHTML = "";
      // Your drafted XV is always `home_team_id` here - only your side
      // gets a "Substitute..." control, never the AI's auto-drafted one
      // (same convention as the interactive tournament's own matches) -
      // unless "watch only" is checked, in which case neither side does.
      // Phase 2 of the global engine switch: Draft mode's own played match
      // now honors the header toggle too, same branch Friendly match
      // (app_navigation.js) pioneered in Phase 1.
      if (getSelectedEngine() === "spatial") {
        await startSpatialModeMatch(
          draftHumanBuilder.teamId, draftAiTeamId, seed, watchOnly ? [] : ["home"],
          "draft-live-match-area", "spatial-controlled-draft", renderDraftSpatialFinishedReport,
          undefined, wireDraftMonteCarloPanel, "draft-report",
        );
      } else {
        await startLiveMatch(
          draftHumanBuilder.teamId, draftAiTeamId, seed, "draft-live-match-area", watchOnly ? "none" : "home", "draft-report", undefined,
          watchOnly ? [] : [draftHumanBuilder.name], undefined, undefined, wireDraftMonteCarloPanel,
        );
      }
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

function renderDraftSpatialFinishedReport(data) {
  const s = data.state;
  document.getElementById("draft-live-match-area").innerHTML = "";
  document.getElementById("draft-report").innerHTML = `
    <h3>Full time</h3>
    <p>${s.home_name} <strong>${s.score_home} - ${s.score_away}</strong> ${s.away_name}</p>
    <p class="muted">Spatial-engine matches don't have a full box-score report yet - only the final score
      is shown here. Switch to "Old Engine" above for the full stats report.</p>`;
}

function updateDraftRunButton() {
  const btn = document.getElementById("draft-run-match");
  const ready = !!(draftHumanBuilder && draftHumanBuilder.teamId && draftAiTeamId);
  btn.disabled = !ready;
  setStatus(document.getElementById("draft-run-hint"), ready ? "" : "Click \"Save team\" on your drafted XV first.", !ready);
  const mcBtn = document.getElementById("draft-mc-run");
  if (mcBtn) mcBtn.disabled = !ready;
}

// `TeamBuilder.renderFinish`'s "Save team" handler calls the global
// `updateRunButton()` (friendly mode's) unconditionally - wrap it so a
// save from the draft-mode builder also refreshes the draft run button
// without friendly mode's own button needing to exist yet.
const _originalUpdateRunButton = updateRunButton;
updateRunButton = function () {
  try { _originalUpdateRunButton(); } catch (e) { /* friendly mode not initialized yet - fine */ }
  if (draftHumanBuilder) updateDraftRunButton();
};

