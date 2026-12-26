// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Draft Cup mode =====================
// FIFA-Ultimate-Team-"Draft"-style: 5 random, position-fitting candidates
// per slot for YOUR squad (`/api/draft_cup/...`, see `api_draft_cup.py`),
// pick your crest, then face 4 INDEPENDENTLY random-drafted AI opponents
// (one per match, each its own distinct random crest) in a best-of-4
// neutral-venue series - one loss or draw anywhere ends the run, 4/4 wins
// lifts the (fictional) Draft Cup via the same `recordTrophyWin` the
// Trophy Cabinet already uses for every real competition.
let draftCupSessionId = null;
let draftCupHumanTeamId = null;
let draftCupOpponentTeamIds = [];
let draftCupHumanCrest = null;
let draftCupOpponentCrests = [];
let draftCupVenue = null;
let draftCupWins = 0;
let draftCupMatchIndex = 1;
const DRAFT_CUP_SERIES_LENGTH = 4;

async function enterDraftCupMode() {
  navTo("screen-draft-cup", "Draft Cup", () => { showScreen("screen-draft-cup"); renderActiveEngineNote(); });
  randomizeBackground();
  draftCupSessionId = null;
  draftCupHumanTeamId = null;
  draftCupOpponentTeamIds = [];
  draftCupWins = 0;
  draftCupMatchIndex = 1;
  renderDraftCupStart();
}

function renderDraftCupStart() {
  const area = document.getElementById("draft-cup-area");
  area.innerHTML = `
    <p class="card-desc">Draft your own 23-man squad one slot at a time - 5 random,
      position-fitting players offered each time, you pick one - then face 4
      independently random-drafted AI opponents in a best-of-4 neutral-venue
      series. Lose or draw once and the series is over; win all four and you
      lift the Draft Cup.</p>
    <button id="draft-cup-open-btn">Start drafting</button>
    <span class="muted" id="draft-cup-start-status"></span>`;
  document.getElementById("draft-cup-open-btn").onclick = async () => {
    const status = document.getElementById("draft-cup-start-status");
    setStatus(status, "building the full player catalog the first time this can take a few minutes - instant after that...");
    try {
      const data = await api("/api/draft_cup/start", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({}),
      });
      draftCupSessionId = data.session_id;
      setStatus(status, "");
      renderDraftCupSlot(data);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

// Players placed on an actual pitch diagram ("sahaya koymak") at their real
// on-field position - same `TEAM_SHEET_FORMATION` coordinates + SVG pitch
// `teamOfTournamentPitchHtml` already uses for Team of the Tournament/Season,
// just with each player's own resolved club/nation crest as the marker and
// their overall (natural_fit) rating added under their name. Used for every
// "squad has taken shape" view in Draft Cup (drafting, the finalized reveal,
// each opponent's preview) - NEVER for the candidate options themselves
// (those stay plain name/nation/position text, per the user's own request:
// crest+overall is for watching a squad take shape, not for the pick
// decision itself).
let _draftCupPitchSvgSeq = 0;
function draftCupPitchSvgHtml(starterEntries) {
  _draftCupPitchSvgSeq += 1;
  const markers = (starterEntries || []).map(e => {
    const pos = TEAM_SHEET_FORMATION[e.slot_label] || {x: 50, y: 50};
    const code = e.crest_code ? logoCodeFor(e.crest_code) : null;
    const logoSrc = code ? LOGOS[code] : null;
    // Some clubs in the registry (defunct ones especially - Worcester
    // Warriors, Wasps, ...) have no crest artwork at all - rather than a
    // silent, unlabeled dot (which left the user unable to tell which
    // team a player was even on), fall back to showing that club/nation's
    // name in the label instead of just their own name.
    const marker = logoSrc
      ? `<image href="${logoSrc}" x="${pos.x - 4.5}" y="${pos.y - 4.5}" width="9" height="9" preserveAspectRatio="xMidYMid meet"/>`
      : `<circle cx="${pos.x}" cy="${pos.y}" r="3.2" class="pitch-dot-home" />`;
    const label = logoSrc ? e.name : `${e.name} (${e.nation})`;
    // One combined line (name/fallback-label + rating), not two stacked
    // lines - `TEAM_SHEET_FORMATION`'s slot spacing (front row especially)
    // was tuned for a single line of text per marker; a second line
    // overlapped the slot above/below it.
    return `<g class="team-of-tournament-marker">${marker}
      <text x="${pos.x}" y="${pos.y + 8.5}">${label} <tspan class="draft-cup-rating-label">${e.natural_fit}</tspan></text></g>`;
  }).join("");
  return `
    <svg class="pitch-svg" id="draft-cup-pitch-svg-${_draftCupPitchSvgSeq}" viewBox="0 0 150 100">
      ${pitchFrameSvg()}
      ${markers}
    </svg>`;
}

// Bench players have no fixed on-field position, so they stay a plain list
// below the pitch - still with their own crest + overall rating, same as
// every starter above.
function draftCupBenchListHtml(benchEntries) {
  if (!benchEntries.length) return "";
  return `
    <div class="muted" style="margin:8px 0 4px">Bench</div>
    <div class="candidates">
      ${benchEntries.map(e => `
        <div class="candidate">
          <span>${e.crest_code ? logoImgHtml(e.crest_code, 20) : ""} ${e.name}</span>
          <span class="fit">${e.natural_fit}</span>
        </div>`).join("")}
    </div>`;
}

function draftCupRosterSoFarHtml(roster) {
  if (!roster.length) return `<p class="muted">(no picks yet)</p>`;
  const starters = roster.filter(p => POSITIONS.includes(p.slot_label));
  const bench = roster.filter(p => !POSITIONS.includes(p.slot_label));
  return `${draftCupPitchSvgHtml(starters)}${draftCupBenchListHtml(bench)}`;
}

function renderDraftCupSlot(state) {
  const area = document.getElementById("draft-cup-area");
  if (state.done) {
    area.innerHTML = `<p>Squad complete - finalizing your Draft XV and the 4 opponents...</p>`;
    finalizeDraftCupSquad();
    return;
  }
  area.innerHTML = `
    <h3>Slot ${state.slot_index + 1} of ${state.total_slots} - ${state.slot_label}</h3>
    <div class="candidates" id="draft-cup-options">
      ${state.options.map(p => `
        <div class="candidate" data-id="${p.id}">
          <span>${p.name} (${p.nation}${p.era ? ", " + p.era : ""}) - ${p.natural_position}</span>
        </div>`).join("")}
    </div>
    <h4 class="muted" style="margin-top:14px">Drafted so far</h4>
    ${draftCupRosterSoFarHtml(state.roster_so_far)}`;
  let picking = false;
  area.querySelectorAll(".candidate").forEach(row => {
    row.onclick = async () => {
      // Guards against a real double-click/rapid-click submitting two
      // `/pick` calls for this same render before it's replaced - without
      // this, a second click can land on a still-live (but logically
      // stale) candidate button and either error out or, worse, draft an
      // unintended extra player.
      if (picking) return;
      picking = true;
      try {
        const data = await api(`/api/draft_cup/${draftCupSessionId}/pick`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({player_id: parseInt(row.dataset.id, 10)}),
        });
        renderDraftCupSlot(data);
      } catch (e) {
        picking = false;
        alert("Could not draft that player: " + e.message);
      }
    };
  });
}

async function finalizeDraftCupSquad() {
  const data = await api(`/api/draft_cup/${draftCupSessionId}/finalize`, {method: "POST"});
  draftCupHumanTeamId = data.human_team_id;
  draftCupOpponentTeamIds = data.opponent_team_ids;
  draftCupVenue = data.venue;
  renderDraftCupReveal(data.human_team, data.opponent_teams);
}

// `team` here is `_team_summary_json`'s shape (see api_draft_cup.py):
// {name, captain, overall, starters: [...slot entries], bench: [...slot entries]}
// - the exact same per-player shape (`slot_label`/`crest_code`/`natural_fit`)
// the live draft's own "drafted so far" view already uses, so the same pitch
// diagram + bench list renders a finalized squad, human or AI opponent alike.
function draftCupSquadHtml(team) {
  return `
    <div class="muted" style="margin-bottom:6px">
      ${team.name}${team.overall !== null && team.overall !== undefined ? ` - overall: <span class="fit">${team.overall}</span>` : ""}
      ${team.captain ? ` - captain: ${team.captain}` : ""}
    </div>
    ${draftCupPitchSvgHtml(team.starters)}
    ${draftCupBenchListHtml(team.bench)}`;
}

function renderDraftCupReveal(humanTeam, opponentTeams) {
  const area = document.getElementById("draft-cup-area");
  const codes = Object.keys(LOGOS);

  const pickDistinctCrest = (avoid) => {
    let pick = codes[Math.floor(Math.random() * codes.length)];
    let guard = 0;
    while (avoid.includes(pick) && codes.length > avoid.length && guard < 30) {
      pick = codes[Math.floor(Math.random() * codes.length)];
      guard += 1;
    }
    return pick;
  };

  area.innerHTML = `
    <h3>Your squad</h3>
    ${draftCupSquadHtml(humanTeam)}
    <h3>Pick your crest</h3>
    <div class="row" id="draft-cup-crest-row">
      ${[...codes].sort(() => Math.random() - 0.5).slice(0, Math.min(5, codes.length))
        .map(c => `<button type="button" class="draft-cup-crest-btn" data-code="${c}">${logoImgHtml(c, 48)}</button>`).join("")}
    </div>
    <div class="muted" id="draft-cup-crest-status"></div>
    <div id="draft-cup-opponents-area" class="row" style="flex-wrap:wrap"></div>
    <div class="row">
      <button id="draft-cup-begin-series-btn" disabled>Begin the series</button>
    </div>`;

  const renderOpponentsPreview = () => {
    const oppArea = document.getElementById("draft-cup-opponents-area");
    oppArea.innerHTML = opponentTeams.map((t, i) => `
      <div style="flex:1; min-width:220px">
        <h4>${logoImgHtml(draftCupOpponentCrests[i], 24)} Opponent ${i + 1} (match ${i + 1})</h4>
        ${draftCupSquadHtml(t)}
      </div>`).join("");
  };

  area.querySelectorAll(".draft-cup-crest-btn").forEach(btn => {
    btn.onclick = () => {
      draftCupHumanCrest = btn.dataset.code;
      draftCupOpponentCrests = [];
      for (let i = 0; i < opponentTeams.length; i++) {
        draftCupOpponentCrests.push(pickDistinctCrest([draftCupHumanCrest, ...draftCupOpponentCrests]));
      }
      area.querySelectorAll(".draft-cup-crest-btn").forEach(b => b.classList.remove("selected"));
      btn.classList.add("selected");
      document.getElementById("draft-cup-crest-status").innerHTML = `Your crest: ${logoImgHtml(draftCupHumanCrest, 20)}`;
      document.getElementById("draft-cup-begin-series-btn").disabled = false;
      renderOpponentsPreview();
    };
  });

  document.getElementById("draft-cup-begin-series-btn").onclick = () => {
    draftCupWins = 0;
    draftCupMatchIndex = 1;
    navTo("screen-draft-cup-series", "Draft Cup series", () => showScreen("screen-draft-cup-series"));
    renderDraftCupSeriesStatus();
    playDraftCupMatch();
  };
}

function renderDraftCupSeriesStatus() {
  const bar = document.getElementById("draft-cup-series-status");
  const opponentCrest = draftCupOpponentCrests[draftCupMatchIndex - 1];
  bar.innerHTML = `
    <strong>Draft Cup</strong> - ${logoImgHtml(draftCupHumanCrest, 22)} You ${draftCupWins} - ${draftCupMatchIndex - 1 - draftCupWins} ${logoImgHtml(opponentCrest, 22)} Rivals ${draftCupMatchIndex}
    <span class="muted">(match ${Math.min(draftCupMatchIndex, DRAFT_CUP_SERIES_LENGTH)} of ${DRAFT_CUP_SERIES_LENGTH} - ${draftCupVenue ? `${draftCupVenue.name}, ${draftCupVenue.city}` : ""})</span>`;
}

function playDraftCupMatch() {
  document.getElementById("draft-cup-series-live-area").innerHTML = "";
  document.getElementById("draft-cup-series-report").innerHTML = "";
  document.getElementById("draft-cup-series-outcome").innerHTML = "";
  const opponentTeamId = draftCupOpponentTeamIds[draftCupMatchIndex - 1];
  // Phase 2 of the global engine switch: same branch as Friendly/Draft mode.
  // Draft Cup's `onDraftCupMatchFinished` expects an old-engine-shaped
  // `state.result` ({score_home, score_away, scoreline}) - a finished
  // spatial session's own `data.state` is reshaped into that via
  // `spatialStateToResultLike` before being handed over, so the series
  // win/loss logic below doesn't need to know which engine just ran.
  if (getSelectedEngine() === "spatial") {
    startSpatialModeMatch(
      draftCupHumanTeamId, opponentTeamId, null, ["home"],
      "draft-cup-series-live-area", "spatial-controlled-draft-cup",
      (data) => {
        document.getElementById("draft-cup-series-live-area").innerHTML = "";
        document.getElementById("draft-cup-series-report").innerHTML = `
          <p class="muted">Spatial-engine matches don't have a full box-score report yet - only the final
            score counts toward the series.</p>`;
        onDraftCupMatchFinished({result: spatialStateToResultLike(data)});
      },
    );
  } else {
    startLiveMatch(
      draftCupHumanTeamId, opponentTeamId, null,
      "draft-cup-series-live-area", "home", "draft-cup-series-report", undefined, undefined,
      onDraftCupMatchFinished,
    );
  }
}

function onDraftCupMatchFinished(state) {
  const result = state.result;
  if (!result) return;
  const humanWonThisMatch = result.score_home > result.score_away;
  const outcome = document.getElementById("draft-cup-series-outcome");

  if (!humanWonThisMatch) {
    outcome.innerHTML = `
      <h3>Series over</h3>
      <p>${result.score_home === result.score_away ? "A draw" : "A loss"} ends the Draft Cup run at
        ${draftCupWins}/${DRAFT_CUP_SERIES_LENGTH} wins. No cup this time.</p>
      <button id="draft-cup-restart-btn">Draft a new squad</button>`;
    document.getElementById("draft-cup-restart-btn").onclick = () => {
      navTo("screen-draft-cup", "Draft Cup", () => showScreen("screen-draft-cup"));
      renderDraftCupStart();
    };
    return;
  }

  draftCupWins += 1;
  draftCupMatchIndex += 1;

  if (draftCupWins >= DRAFT_CUP_SERIES_LENGTH) {
    renderDraftCupSeriesStatus();
    recordTrophyWin("draft_cup", String(new Date().getFullYear()), result.scoreline, "Your Draft XV");
    outcome.innerHTML = `
      <h3>Draft Cup won!</h3>
      <p>4/4 - final scoreline ${result.scoreline}. Added to your Trophy Cabinet.</p>
      <button id="draft-cup-restart-btn">Draft a new squad</button>`;
    document.getElementById("draft-cup-restart-btn").onclick = () => {
      navTo("screen-draft-cup", "Draft Cup", () => showScreen("screen-draft-cup"));
      renderDraftCupStart();
    };
    return;
  }

  renderDraftCupSeriesStatus();
  outcome.innerHTML = `
    <h3>Match ${draftCupMatchIndex - 1} won (${result.scoreline})</h3>
    <button id="draft-cup-next-match-btn">Play match ${draftCupMatchIndex}</button>`;
  document.getElementById("draft-cup-next-match-btn").onclick = playDraftCupMatch;
}
