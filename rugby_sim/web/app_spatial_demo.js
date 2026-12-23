// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Spatial Engine Demo (experimental, Phase 6) =====================
// Standalone tech demo for the in-progress 30-agent spatial engine
// (rugby_sim/engine/spatial/, see SPATIOTEMPORAL.md) - polls its own
// isolated backend session (/api/spatial_demo/...), unrelated to any real
// match mode's state. Reuses the same viewBox="0 0 150 100" coordinate
// convention as the real pitch SVG (see app_live_match.js's pitchFrameSvg
// comment), scaled from the spatial engine's own metre-based field
// dimensions rather than sharing that function directly (it's tightly
// coupled to the team-level MatchEngine's zone model).

let spatialDemoSessionId = null;
let spatialDemoPollTimer = null;
let spatialDemoFieldXMax = 120; // overwritten once the first state arrives
let spatialDemoFieldYMax = 70;

function enterSpatialDemoMode() {
  navTo("screen-spatial-demo", "Spatial Engine Demo", () => showScreen("screen-spatial-demo"));
  stopSpatialDemoPolling();
  if (typeof stopSpatialLiveHighlights === "function") stopSpatialLiveHighlights();
  stopSpatialControlledMatch();
  document.getElementById("spatial-demo-area").innerHTML =
    `<p class="muted">Click "Start test match" above to run the dot-animation test.</p>`;
  // Phase 7.8: the fixed-demo-teams button now runs the event-paced
  // highlight-reel presentation (app_spatial_live.js) instead of the old
  // continuous bare-dot polling loop - `startSpatialDemo`/
  // `renderSpatialDemoState` below are kept, and `/api/spatial_demo/start`+
  // `/state` are untouched on the backend, but neither is driven by this
  // screen's buttons any more.
  document.getElementById("spatial-demo-start-btn").onclick =
    () => startSpatialLiveHighlights("spatial-demo-area");
  initSpatialMatchSetup();
}

// ===================== Phase 7.9b: fixed-matchup live-controlled flow =====================
// Mirrors the real "Animation test" screen's own fixed Hall of Fame Legends
// vs. 2026 World Rugby Dream Team matchup exactly - no team-building step
// (the backend now defaults to that same matchup whenever no team id is
// passed, see api_spatial_demo.py). This replaces the earlier Phase 7.7/7.9
// "build your own squad vs an AI opponent" flow, which contradicted the
// Animation test reference's own no-team-building convention (user's
// explicit correction). Only the tactics picker survives from that flow -
// the matchup itself is fixed, so there is nothing left to build.
let spatialMatchInitialized = false;

function initSpatialMatchSetup() {
  if (spatialMatchInitialized) return;
  spatialMatchInitialized = true;
  document.getElementById("spatial-match-start-btn").onclick = startSpatialMatch;
  // Reuse the real tactics-picker component (app_navigation.js, same
  // `tacticsPickerHtml`/`readTactics` every real mode's own team-management
  // screen uses) - `readTactics` already returns the exact
  // {"attack_shape": "forward_heavy", ...} shape `team_tactics.build_stance`
  // parses, so this is a straight wire-through, no new tactics UI invented.
  // The AI opponent's panel is a plain "AI-controlled" card (it genuinely
  // gets a randomized stance, not one derived from its own attributes the
  // way a real match_engine.py opponent would).
  document.getElementById("spatial-tactics-home").innerHTML =
    tacticsPickerHtml("spatial-tactics-home", "Hall of Fame Legends'");
  document.getElementById("spatial-tactics-away").innerHTML =
    `<div class="tactics-panel"><h5>World Rugby Dream Team tactics</h5>
      <p class="muted" style="margin:0">AI-controlled - plays a randomized gameplan each match (not editable here).</p>
    </div>`;
}

// ===================== Phase 7.9c: real pausable live control =====================
// Replaces the Phase 7.9b "pick tactics, then watch a highlight reel" flow
// for THIS button only (the plain "Start test match" button above is
// untouched - it keeps using the fire-and-forget highlight-reel job, which
// has no pause points by design). This instead starts a genuine
// `/api/spatial_demo/start` session with `manual_control: ["home"]` (so the
// human side's own penalties pause for a real decision instead of being
// auto-picked, see `simulation.py`'s `_award_penalty`), and polls/renders it
// continuously - same shared `pitchSvgHtml`/`playerDotMarkup`/
// `broadcastScoreboardHtml` components the highlight-reel viewer already
// uses, same `spatialLiveToViewX`/`spatialLiveToViewY` coordinate mapping
// (app_spatial_live.js) - just driven by a live poll loop with manager
// controls layered on top, instead of paging through pre-recorded windows.
let spatialControlledSessionId = null;
let spatialControlledPollTimer = null;
let spatialControlledColors = null;
let spatialControlledSpeed = 1;
// Which DOM container this session renders into, and the prefix every
// element it creates inside that container uses for its own id - lets the
// SAME controller be reused from a different screen (e.g. Friendly match,
// Phase 1 of the global engine switch) without its ids colliding with
// another screen's own leftover (hidden, not removed from the DOM) markup
// from an earlier visit. Only one spatial-controlled session is ever
// genuinely polling at a time (every entry point calls
// `stopSpatialControlledMatch()` first), so these are plain globals, not
// per-instance state.
let spatialControlledMountId = "spatial-match-area";
let spatialControlledIdPrefix = "spatial-controlled";
// Called once this session's match reaches full time (see `finished` on the
// `/state` response) - `null` for the plain demo screen (nothing further to
// do beyond freezing the view), or a callback a caller like Friendly match
// passes in to hand off to its own "match finished" screen.
let spatialControlledOnFinished = null;

async function startSpatialMatch() {
  const homeTactics = readTactics("spatial-tactics-home");
  const awayTactics = {
    attack_shape: ["forward_heavy", "balanced", "backs_heavy"][Math.floor(Math.random() * 3)],
    defensive_style: ["blitz", "balanced", "drift"][Math.floor(Math.random() * 3)],
    kick_tendency: ["kick_heavy", "balanced", "ball_in_hand"][Math.floor(Math.random() * 3)],
  };
  await startSpatialControlledSession({
    seed: Math.floor(Math.random() * 100000),
    manual_control: ["home"],
    home_tactics: homeTactics,
    away_tactics: awayTactics,
  }, {mountId: "spatial-match-area", idPrefix: "spatial-controlled", onFinished: null});
}

// Generic "start a live-controlled spatial match" entry point - `body` is
// whatever `/api/spatial_demo/start` accepts (seed/home_team_id/
// away_team_id/manual_control/home_tactics/away_tactics); `opts.mountId` is
// the container element this session renders into, `opts.idPrefix`
// namespaces every element this controller creates inside it, and
// `opts.onFinished(data)` (optional) is called once instead of continuing
// to poll once the match reaches full time (see `finished` on the `/state`
// response, `api_spatial_demo.py`). Used by both the demo screen's own
// "Start live-controlled match" button above and, since Phase 1 of the
// global engine switch, Friendly match (`app_live_match.js`).
async function startSpatialControlledSession(body, opts) {
  opts = opts || {};
  spatialControlledMountId = opts.mountId || "spatial-match-area";
  spatialControlledIdPrefix = opts.idPrefix || "spatial-controlled";
  spatialControlledOnFinished = opts.onFinished || null;
  spatialControlledTacticsSourceId = opts.tacticsSourceId || "spatial-tactics-home";

  stopSpatialDemoPolling();
  if (typeof stopSpatialLiveHighlights === "function") stopSpatialLiveHighlights();
  stopSpatialControlledMatch();
  const area = document.getElementById(spatialControlledMountId);
  area.innerHTML = `<p class="muted">Starting match...</p>`;

  let data;
  try {
    data = await api("/api/spatial_demo/start", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body || {}),
    });
  } catch (e) {
    showError(area, "Error: " + (e.message || e));
    return;
  }
  spatialControlledSessionId = data.session_id;
  spatialControlledColors = resolveTeamColors(data.state.home_name, data.state.away_name);
  renderSpatialControlledMatch(data);
  spatialControlledPollTimer = setInterval(pollSpatialControlledMatch, 150);
}

function stopSpatialControlledMatch() {
  if (spatialControlledPollTimer) {
    clearInterval(spatialControlledPollTimer);
    spatialControlledPollTimer = null;
  }
  spatialControlledSessionId = null;
  spatialControlledControlsSignature = null;
  spatialControlledSpeed = 1;
}

async function pollSpatialControlledMatch() {
  if (!spatialControlledSessionId) return;
  try {
    const data = await api(`/api/spatial_demo/${spatialControlledSessionId}/state?speed=${spatialControlledSpeed}`);
    renderSpatialControlledMatch(data);
  } catch (e) {
    stopSpatialControlledMatch();
  }
}

function spatialControlledSetSpeed(speed) {
  spatialControlledSpeed = speed;
  const container = document.getElementById("spatial-controlled-controls");
  if (container) {
    container.querySelectorAll("[data-speed]").forEach(btn => {
      btn.classList.toggle("active", parseInt(btn.dataset.speed, 10) === speed);
    });
  }
}

async function spatialControlledCall(path, body) {
  if (!spatialControlledSessionId) return;
  try {
    const data = await api(`/api/spatial_demo/${spatialControlledSessionId}/${path}`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body || {}),
    });
    renderSpatialControlledMatch(data);
  } catch (e) {
    const area = document.getElementById(spatialControlledMountId);
    if (area) showError(area, "Error: " + (e.message || e));
  }
}

// Manager-controls panel: pause/resume, a mid-match tactics re-apply, a
// manual substitution (on-field position -> a specific bench player) and a
// manual position swap (two on-field positions) - functionally equivalent
// to `app_live_match.js`'s own bench-drag-drop/tactics-panel controls, but
// built as plain selects/buttons rather than reusing that drag-drop markup
// directly (that component is tightly coupled to `match_engine.py`'s own
// lineup/bench shape, not this engine's per-tick agent list).
function spatialControlledControlsHtml(data) {
  const idp = spatialControlledIdPrefix;
  const homeAgents = (data.state.agents || []).filter(a => a.team_side === "home");
  const positionOptions = homeAgents
    .map(a => `<option value="${a.position}">${a.position} - ${a.player_name}</option>`).join("");
  const bench = (data.bench && data.bench.home) || [];
  const benchOptions = bench
    .map(p => `<option value="${p.id}">${p.name} (${p.natural_position})</option>`).join("");
  const subsUsed = (data.subs_used && data.subs_used.home) || 0;

  const pending = data.pending_penalty;
  const penaltyHtml = pending ? `
    <div class="tactics-panel" style="border-color:#d32f2f">
      <h5>Penalty to ${pending.team === "home" ? "you" : "the opponent"} - your decision</h5>
      <p class="muted" style="margin:4px 0">${pending.distance_m}m out.</p>
      <div class="row" style="gap:8px; flex-wrap:wrap;">
        <button type="button" onclick="spatialControlledCall('decide_penalty', {choice:'posts'})"
          ${pending.can_go_for_posts ? "" : "disabled"}>Kick at posts</button>
        <button type="button" onclick="spatialControlledCall('decide_penalty', {choice:'touch'})">Kick to touch</button>
        <button type="button" onclick="spatialControlledCall('decide_penalty', {choice:'quick_tap'})">Quick tap</button>
        <button type="button" onclick="spatialControlledCall('decide_penalty', {choice:'scrum'})">Elect scrum</button>
        <button type="button" class="muted" onclick="spatialControlledCall('decide_penalty', {choice:'auto'})">Let the AI decide</button>
      </div>
    </div>` : "";

  return `
    <div class="tactics-panel">
      <h5>Manager controls</h5>
      <div class="row" style="gap:8px; flex-wrap:wrap; margin-bottom:10px;">
        ${data.paused && !pending
          ? `<button type="button" onclick="spatialControlledCall('resume')">Resume</button>`
          : `<button type="button" onclick="spatialControlledCall('pause')" ${pending ? "disabled" : ""}>Pause</button>`}
        <button type="button" onclick="spatialControlledTacticsApply()">Apply tactics change</button>
      </div>
      <div class="row" style="gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:10px;">
        <span class="muted">Speed:</span>
        ${[1, 2, 4, 8].map(speed => `
          <button type="button" data-speed="${speed}" onclick="spatialControlledSetSpeed(${speed})"
            style="${spatialControlledSpeed === speed ? "font-weight:bold; border-color:#1976d2;" : ""}">${speed}x</button>
        `).join("")}
      </div>
      ${penaltyHtml}
      <div class="row" style="gap:8px; flex-wrap:wrap; align-items:flex-end;">
        <label class="tactics-axis"><span class="muted">Bring off</span>
          <select id="${idp}-sub-off">${positionOptions}</select></label>
        <label class="tactics-axis"><span class="muted">Bring on (bench, ${subsUsed}/8 used)</span>
          <select id="${idp}-sub-on">${benchOptions || "<option>(bench empty)</option>"}</select></label>
        <button type="button" onclick="spatialControlledSubstitute()" ${bench.length ? "" : "disabled"}>Substitute</button>
      </div>
      <div class="row" style="gap:8px; flex-wrap:wrap; align-items:flex-end; margin-top:8px;">
        <label class="tactics-axis"><span class="muted">Swap A</span>
          <select id="${idp}-swap-a">${positionOptions}</select></label>
        <label class="tactics-axis"><span class="muted">Swap B</span>
          <select id="${idp}-swap-b">${positionOptions}</select></label>
        <button type="button" onclick="spatialControlledSwap()">Swap positions</button>
      </div>
    </div>`;
}

// The underlying attack_shape/defensive_style effect on backline width/
// press-range is real (utility_ai.py) but small (+-25-30%), so a user
// applying a tactics change mid-match got no feedback that anything
// happened at all beyond a possibly-unnoticeable shift a few seconds later
// (Phase 7.18 item #4). Presentation-only fix: show a brief confirmation
// banner for a few seconds after applying, without touching the actual
// effect magnitude (that's a separate, calibration-risking change - not
// made here).
let spatialControlledTacticsAppliedAt = 0;
const SPATIAL_TACTICS_BANNER_MS = 4000;
// Which `tacticsPickerHtml`/`readTactics` id-prefix the "Apply tactics
// change" button reads from - defaults to the demo screen's own fixed
// tactics panel, overridable via `startSpatialControlledSession`'s
// `opts.tacticsSourceId` for a caller (e.g. Friendly match) that renders its
// own tactics picker elsewhere on the page under a different id.
let spatialControlledTacticsSourceId = "spatial-tactics-home";

function spatialControlledTacticsApply() {
  spatialControlledTacticsAppliedAt = Date.now();
  spatialControlledCall("set_tactics", {team: "home", tactics: readTactics(spatialControlledTacticsSourceId)});
}

function spatialControlledSubstitute() {
  const idp = spatialControlledIdPrefix;
  const position = document.getElementById(`${idp}-sub-off`)?.value;
  const benchPlayerId = parseInt(document.getElementById(`${idp}-sub-on`)?.value, 10);
  if (!position || !benchPlayerId) return;
  spatialControlledCall("substitute", {team: "home", position, bench_player_id: benchPlayerId});
}

function spatialControlledSwap() {
  const idp = spatialControlledIdPrefix;
  const a = document.getElementById(`${idp}-swap-a`)?.value;
  const b = document.getElementById(`${idp}-swap-b`)?.value;
  if (!a || !b) return;
  spatialControlledCall("swap", {team: "home", position_a: a, position_b: b});
}

function renderSpatialControlledMatch(data) {
  const idp = spatialControlledIdPrefix;
  const area = document.getElementById(spatialControlledMountId);
  const s = data.state;
  // Full time (see `finished` on the `/state` response, api_spatial_demo.py)
  // - stop polling and, if a caller gave us one (e.g. Friendly match), hand
  // off to its own "match finished" screen instead of continuing to render
  // this live view. The demo screen (no `onFinished`) just freezes on this
  // last frame with a "Full time" status line below.
  if (data.finished) {
    stopSpatialControlledMatch();
    if (spatialControlledOnFinished) {
      spatialControlledOnFinished(data);
      return;
    }
  }
  const colors = spatialControlledColors || (spatialControlledColors = resolveTeamColors(s.home_name, s.away_name));
  const sbCfg = {
    homeName: s.home_name, awayName: s.away_name,
    // `broadcastScoreboardHtml` interpolates these directly into a template
    // literal (`${cfg.homeCode}`) - passing `null` rendered the literal text
    // "null" next to each team name (the "null vs ..." bug the user
    // reported). The live-controlled session's state has no short-code
    // field (unlike the highlight-reel job's `home_short_code`), so an
    // empty string is the correct "no code" value here, not `null`.
    homeCode: "", awayCode: "",
    scoreHome: s.score_home, scoreAway: s.score_away,
    minute: Math.max(1, Math.floor(s.clock_seconds / 60) + 1),
    homeTries: 0, awayTries: 0, activeCardsHome: [], activeCardsAway: [],
    competitionLogoSrc: null,
  };
  // Phase 7.16: the backend already streams `substituting`/`celebrating`
  // per-agent every poll (snapshots.py) and genuinely walks the outgoing/
  // incoming players between their real positions tick-by-tick (no
  // teleport) - the earlier "pops instead of animating" report was this
  // highlight ring never being drawn here at all (it was only ever drawn by
  // the old, now button-disconnected `renderSpatialDemoState`), not a
  // missing-motion bug. Threading the flag through makes the already-real
  // walk-off/walk-on visually legible during the 150ms poll loop.
  const dots = (s.agents || []).map(a => {
    let highlightColor;
    if (a.celebrating) highlightColor = "#ffd700";
    else if (a.substituting) highlightColor = "#ff9800";
    return playerDotMarkup(
      {name: a.player_name, position: a.position, isHome: a.team_side === "home",
       x: spatialLiveToViewX(a.x), y: spatialLiveToViewY(a.y), highlightColor}, colors,
    );
  }).join("");
  const ball = ballDotMarkup({x: spatialLiveToViewX(s.ball.x), y: spatialLiveToViewY(s.ball.y)});
  // Phase 7.16: `pending_penalty.point` is known the instant the penalty is
  // awarded (simulation.py's `_award_penalty`), before the manager even
  // picks a decision - draw a flag/target marker there so the kick spot is
  // visible while the manager is deciding, not just a text caption.
  const penaltySpot = data.pending_penalty
    ? `<g transform="translate(${spatialLiveToViewX(data.pending_penalty.point[0])},${spatialLiveToViewY(data.pending_penalty.point[1])})">
         <circle r="3.2" fill="none" stroke="#ff1744" stroke-width="0.5" stroke-dasharray="1,1"/>
         <circle r="0.7" fill="#ff1744"/>
       </g>` : "";
  // Fix (2026-12-22): the conversion itself already runs correctly
  // (`post_try_pending` in simulation.py), but this renderer never drew
  // anything for it - a user watching this screen could not tell a
  // conversion was even being attempted, only that the score updated a few
  // seconds later. Same marker convention as the penalty spot above (same
  // primitive, same dashed-ring pattern), drawn at the actual try point
  // (`try_x`/`try_y`, the carrier's real position when they scored) for the
  // whole celebration/pre-conversion window.
  const conversionSpot = s.post_try_pending
    ? `<g transform="translate(${spatialLiveToViewX(s.post_try_pending.try_x)},${spatialLiveToViewY(s.post_try_pending.try_y)})">
         <circle r="3.2" fill="none" stroke="#ffd700" stroke-width="0.5" stroke-dasharray="1,1"/>
         <circle r="0.7" fill="#ffd700"/>
       </g>` : "";

  // Bug found via real hands-on testing (2026-12-22, Phase 7.18): this whole
  // function used to be `area.innerHTML = ...${spatialControlledControlsHtml(data)}`,
  // rebuilding the manager-controls <select> elements from scratch on EVERY
  // 150ms poll tick. A native <select> dropdown is destroyed the instant its
  // DOM node is replaced, so any open "Bring off"/"Bring on" dropdown closed
  // itself within 150ms of being opened - a user could never complete a
  // click-open-then-click-option interaction in time, making the controls
  // appear completely unclickable. Fix: the pitch/scoreboard (no interactive
  // elements, safe to replace every poll) now live in their own container;
  // the controls panel lives in a separate, persistent container that is
  // only rebuilt when its actual options change (see
  // `updateSpatialControlledControls` below), preserving in-progress
  // dropdown selections across polls that don't change the roster/bench.
  if (!document.getElementById(`${idp}-controls`)) {
    area.innerHTML = `
      <div id="${idp}-sb"></div>
      <p id="${idp}-status" class="muted"></p>
      <svg id="${idp}-pitch" class="pitch-svg" viewBox="0 0 150 100">${pitchFrameSvg()}<g id="${idp}-dots"></g></svg>
      <div id="${idp}-controls"></div>`;
  }
  const tacticsBannerActive = Date.now() - spatialControlledTacticsAppliedAt < SPATIAL_TACTICS_BANNER_MS;
  document.getElementById(`${idp}-status`).textContent =
    data.finished ? `Full time - final score ${s.score_home} - ${s.score_away}.`
    : tacticsBannerActive ? "Tactics applied - backline width/press-range adjusted for the rest of the match."
    : data.paused ? (data.pending_penalty ? "Paused - penalty decision pending." : "Paused.")
    : s.post_try_pending ? `Try! Conversion pending... t=${s.clock_seconds.toFixed(0)}s`
    : `t=${s.clock_seconds.toFixed(0)}s, phase=${s.phase_of_play}`;
  document.getElementById(`${idp}-dots`).innerHTML = `${dots}${ball}${penaltySpot}${conversionSpot}`;
  document.getElementById(`${idp}-sb`).innerHTML = broadcastScoreboardHtml(sbCfg, `${idp}-sb-inner`);
  if (!data.finished) updateSpatialControlledControls(data);
}

// Only rebuilds the <select>-bearing controls panel when something that
// actually changes its OPTIONS changes (paused state, pending penalty,
// bench roster, on-field roster, subs-used count) - not on every poll tick -
// and restores whichever option the user had selected beforehand if it's
// still a valid choice, so an in-progress "Bring off"/"Bring on" pick
// survives the next poll instead of resetting to the first option.
let spatialControlledControlsSignature = null;
function updateSpatialControlledControls(data) {
  const bench = (data.bench && data.bench.home) || [];
  const homeAgents = (data.state.agents || []).filter(a => a.team_side === "home");
  const signature = JSON.stringify({
    paused: !!data.paused,
    pending: data.pending_penalty ? data.pending_penalty.team : null,
    bench: bench.map(p => p.id),
    positions: homeAgents.map(a => a.position),
    subsUsed: (data.subs_used && data.subs_used.home) || 0,
  });
  if (signature === spatialControlledControlsSignature) return;
  spatialControlledControlsSignature = signature;
  const idp = spatialControlledIdPrefix;
  const container = document.getElementById(`${idp}-controls`);
  const preserved = {};
  [`${idp}-sub-off`, `${idp}-sub-on`, `${idp}-swap-a`, `${idp}-swap-b`].forEach(id => {
    const el = document.getElementById(id);
    if (el) preserved[id] = el.value;
  });
  container.innerHTML = spatialControlledControlsHtml(data);
  Object.keys(preserved).forEach(id => {
    const el = document.getElementById(id);
    if (el && [...el.options].some(o => o.value === preserved[id])) el.value = preserved[id];
  });
}

function stopSpatialDemoPolling() {
  if (spatialDemoPollTimer) {
    clearInterval(spatialDemoPollTimer);
    spatialDemoPollTimer = null;
  }
}

async function startSpatialDemo() {
  stopSpatialDemoPolling();
  const area = document.getElementById("spatial-demo-area");
  area.innerHTML = `<p class="muted">Starting demo...</p>`;

  const data = await api("/api/spatial_demo/start", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({seed: Math.floor(Math.random() * 100000)}),
  });
  spatialDemoSessionId = data.session_id;
  renderSpatialDemoState(data.state);
  // 100ms poll paired with the backend's 2-ticks-per-poll (api_spatial_demo.py)
  // keeps the same ~1.33x sim-time-per-wall-clock-second ratio as the old
  // 300ms/6-ticks pairing, just refreshed 3x as often for smoother motion.
  spatialDemoPollTimer = setInterval(pollSpatialDemoState, 100);
}

async function pollSpatialDemoState() {
  if (!spatialDemoSessionId) return;
  try {
    const data = await api(`/api/spatial_demo/${spatialDemoSessionId}/state`);
    renderSpatialDemoState(data.state);
  } catch (e) {
    stopSpatialDemoPolling();
  }
}

function spatialDemoScaleX(x) {
  return (x / spatialDemoFieldXMax) * 150;
}
function spatialDemoScaleY(y) {
  return (y / spatialDemoFieldYMax) * 100;
}

function renderSpatialDemoState(state) {
  // The spatial engine's field is ~120m x 70m (pitch + in-goal areas) - see
  // rugby_sim/engine/spatial/constants.py. Hardcoded here rather than
  // fetched, since this demo doesn't need to handle a variable pitch size.
  spatialDemoFieldXMax = 120;
  spatialDemoFieldYMax = 70;

  const dots = state.agents.map(a => {
    const cx = spatialDemoScaleX(a.x).toFixed(1);
    const cy = spatialDemoScaleY(a.y).toFixed(1);
    const fill = a.team_side === "home" ? "#1976d2" : "#d32f2f";
    const isCarrier = state.ball.carrier === a.player_name;
    // Phase 7.5/7.6 visual cues, same priority as the carrier ring above -
    // a substituting or celebrating agent is never also the ball carrier in
    // practice (both exclude the agent from gameplay first), but if they
    // ever overlap, celebration takes visual priority (rarer/more notable).
    let stroke = "none";
    if (a.celebrating) stroke = "#ffd700";
    else if (a.substituting) stroke = "#ff9800";
    else if (isCarrier) stroke = "#ffeb3b";
    return `<circle cx="${cx}" cy="${cy}" r="${isCarrier ? 2.6 : 2.0}" fill="${fill}" ` +
      `stroke="${stroke}" stroke-width="0.6"/>`;
  }).join("");

  const ballCx = spatialDemoScaleX(state.ball.x).toFixed(1);
  const ballCy = spatialDemoScaleY(state.ball.y).toFixed(1);
  const ball = `<circle cx="${ballCx}" cy="${ballCy}" r="1.1" fill="#ffffff"/>`;

  const area = document.getElementById("spatial-demo-area");
  area.innerHTML = `
    <div class="row" style="gap:16px; flex-wrap:wrap;">
      <span><strong>${state.home_name}</strong> (blue) vs
        <strong>${state.away_name}</strong> (red)</span>
      <span>t=${state.clock_seconds.toFixed(1)}s</span>
      <span>phase=${state.phase_of_play}</span>
      <span>possession=${state.possession || "-"}</span>
      <span><strong>Score: ${state.score_home} - ${state.score_away}</strong></span>
      <span>Referee: ${state.referee_name || "-"}</span>
    </div>
    <svg class="pitch-svg" viewBox="0 0 150 100" style="background:#2e7d32; width:100%; max-width:900px;">
      <rect x="0" y="0" width="150" height="100" fill="none" stroke="#fff" stroke-width="0.5"/>
      ${dots}
      ${ball}
    </svg>
  `;
}
