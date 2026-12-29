// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Screen navigation (mode-select -> friendly|tournament) =====================
// A tiny view-stack: each entry is {label, onClick} - onClick re-shows that
// screen (and is what the breadcrumb button does). The page starts on
// mode-select; friendly/tournament setup is deferred until the user
// actually picks that mode, so nothing heavy (team builders, tournament
// options fetch) runs before it's needed.
let navStack = [];
let friendlyInitialized = false;
let tournamentInitialized = false;

function renderBreadcrumb() {
  const box = document.getElementById("breadcrumb");
  box.innerHTML = navStack.map((entry, i) => {
    const isLast = i === navStack.length - 1;
    const sep = i > 0 ? `<span class="sep">/</span>` : "";
    return `${sep}<button class="crumb" data-i="${i}" ${isLast ? "disabled" : ""}>${entry.label}</button>`;
  }).join("");
  box.querySelectorAll(".crumb").forEach(btn => {
    btn.onclick = () => {
      const i = parseInt(btn.dataset.i, 10);
      navStack = navStack.slice(0, i + 1);
      navStack[i].onShow();
      renderBreadcrumb();
    };
  });
}

function showScreen(id) {
  document.querySelectorAll(".screen").forEach(el => el.classList.add("hidden"));
  document.getElementById(id).classList.remove("hidden");
}

function navTo(id, label, onShow) {
  navStack.push({label, onShow});
  onShow();
  renderBreadcrumb();
}

function navReset() {
  navStack = [];
  navTo("screen-mode-select", "What If Rugby Edition", () => {
    showScreen("screen-mode-select");
    randomizeBackground();
  });
}

// Unlike Tournament/Season mode (which deliberately keep an in-progress
// run alive across navigation - an explicit "Restart" button there, per
// the user's own request - Friendly mode has no such button and is
// expected to reset itself plainly every time it's (re-)entered, same as
// Draft mode and Classic Matches already do. Rebuilds both TeamBuilders
// and wipes any previous report/live-match/Monte-Carlo content; called
// from `navTo`'s `onShow`, which (unlike the rest of this function's
// body) fires on EVERY entry, not just the first.
// Renders whichever panel matches the side's current Human/AI choice -
// called on reset AND whenever a control select changes, so switching a
// side's mode mid-setup always replaces its panel cleanly rather than
// leaving a stale half-built `TeamBuilder` fighting an `AutoDraftSidePanel`
// (or vice versa) for the same DOM node.
function renderFriendlySidePanel(side) {
  const control = document.getElementById(`friendly-${side}-control`);
  const isAi = control && control.value === "ai";
  const builder = isAi ? new AutoDraftSidePanel(side, {allowDreamTeam: true}) : new TeamBuilder(side, {allowDreamTeam: true});
  if (side === "home") homeBuilder = builder; else awayBuilder = builder;
  updateRunButton();
}

function resetFriendlyScreen() {
  // A spatial-engine match started from this screen (Phase 1 of the global
  // engine switch) polls in the background exactly like the Extras demo
  // screen's own live-controlled match - stop it on every (re-)entry here,
  // same as `enterSpatialDemoMode` already does for its own screen, so
  // leaving mid-match and coming back never leaves a stale poll running
  // against a now-hidden container.
  if (typeof stopSpatialControlledMatch === "function") stopSpatialControlledMatch();
  document.getElementById("friendly-home-control").value = "human";
  document.getElementById("friendly-away-control").value = "human";
  renderFriendlySidePanel("home");
  renderFriendlySidePanel("away");
  document.getElementById("report").innerHTML = "";
  document.getElementById("live-match-area").innerHTML = "";
  const setupEl = document.getElementById("friendly-setup");
  if (setupEl) setupEl.classList.remove("hidden");
}

// User-reported layout fix: the pre-match "run the same two lineups many
// times" comparison used to be a permanently-visible panel at the bottom of
// the team-builder screen (its own blurb + "Number of simulations" input),
// pushing the actual kickoff screen further down the page and duplicating
// the live match's own mid-match "Monte Carlo preview" tab. Now it's just a
// "Monte Carlo match" button on the real pre-kickoff screen
// (`renderPreMatchScreen`) that reveals this same small panel in place,
// using whichever two sides were just built on this screen - unaffected by
// the live session itself (a Monte Carlo run is a batch of fresh standalone
// matches, not tied to the paused live session's own state).
function wireFriendlyMonteCarloPanel(container) {
  container.innerHTML = `
    <div class="match-controls">
      <label class="muted">Number of simulations: <input type="number" id="prematch-mc-runs" value="100" min="1" max="300" style="width:90px"></label>
      <button id="prematch-mc-run">Run Monte Carlo</button>
      <span class="muted" id="prematch-mc-status"></span>
    </div>
    <div id="prematch-mc-report"></div>`;
  document.getElementById("prematch-mc-run").onclick = async () => {
    const status = document.getElementById("prematch-mc-status");
    const engine = getSelectedEngine();
    // Spatial-engine Monte Carlo is a real but much smaller-sample feature
    // (see `spatial_monte_carlo.py`'s module docstring) - a full match
    // costs ~40s even after optimization, so its own run-count cap (16,
    // one-to-two parallel batches) is far below the Old Engine's (300).
    const n = clampMonteCarloRuns(parseInt(document.getElementById("prematch-mc-runs").value, 10) || 100, engine);
    setStatus(status, engine === "spatial"
      ? `simulating ${n} matches on the Spatial Engine - this takes noticeably longer (~90s-3min)...`
      : `simulating ${n} matches...`);
    document.getElementById("prematch-mc-report").innerHTML = "";
    try {
      const data = await api("/api/match/monte_carlo", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({home_team_id: homeBuilder.teamId, away_team_id: awayBuilder.teamId, n, engine}),
      });
      const mcBox = document.getElementById("prematch-mc-report");
      mcBox.innerHTML = monteCarloReportHtml(data, homeBuilder.name, awayBuilder.name);
      wireCollapsibles(mcBox);
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

async function enterFriendlyMode() {
  navTo("screen-friendly", "Friendly match", () => {
    showScreen("screen-friendly");
    resetFriendlyScreen();
    renderActiveEngineNote();
  });
  randomizeBackground();
  if (friendlyInitialized) return;
  friendlyInitialized = true;

  document.getElementById("friendly-home-control").onchange = () => renderFriendlySidePanel("home");
  document.getElementById("friendly-away-control").onchange = () => renderFriendlySidePanel("away");
}

async function enterTournamentMode() {
  navTo("screen-tournament", "Tournament mode", () => {
    showScreen("screen-tournament");
    renderActiveEngineNote();
    if (tournamentInitialized) renderTournamentTypePicker();
  });
  randomizeBackground();
  if (tournamentInitialized) return;
  tournamentInitialized = true;
  await setupTournamentUI();
}

// Picks one of the cached, freely-licensed stadium photos (see
// background_image.py) at random for the blurred menu-screen background,
// and shows its required CC attribution in the corner. Re-randomized (never
// twice in a row - see `randomizeBackground`) each time the main
// mode-select screen or one of the 3 top-level modes is entered, not on
// every sub-screen navigation within a mode. Silently does nothing if none
// are cached (plain dark background instead) - a visual nicety, never
// blocks anything.
let backgroundEntries = null;
let lastBackgroundKey = null;

async function setupBackgroundPhoto() {
  try {
    const res = await api("/api/backgrounds");
    backgroundEntries = Object.entries(res.backgrounds || {}); // [[key, {url, caption, license, author}], ...]
    randomizeBackground();
  } catch (e) {
    // no photo, no problem
  }
}

function randomizeBackground() {
  if (!backgroundEntries || !backgroundEntries.length) return;
  let candidates = backgroundEntries;
  if (backgroundEntries.length > 1 && lastBackgroundKey) {
    candidates = backgroundEntries.filter(([key]) => key !== lastBackgroundKey);
  }
  const [key, chosen] = candidates[Math.floor(Math.random() * candidates.length)];
  lastBackgroundKey = key;
  document.documentElement.style.setProperty("--bg-photo", `url("${chosen.url}")`);
  const attr = document.getElementById("bg-attribution");
  if (attr) {
    attr.textContent = `${chosen.caption} - ${chosen.author} (${chosen.license}), via Wikimedia Commons`;
  }
}

// Manager-selectable tactics (match-engine-depth, manager-controls pass):
// lets the user pick a real pre-match gameplan for their own team instead
// of the engine always deriving it live from the squad's own attributes
// (`_attack_shape_tendency`/`_defensive_style`/`_kick_tendency` in
// match_engine.py). "Auto (squad decides)" is the default and preserves
// every prior match's exact behavior - nothing changes unless the manager
// actually picks something. Keyed to TACTIC_CHOICES server-side.
// Shared by every "historical squad" picker (TeamBuilder's own + Draft
// mode's) - one real base path per competition code, so adding a new
// historical competition only means one new entry here.
const HISTORICAL_COMPETITION_API_PATHS = {
  rwc: "/api/historical_rwc", sn: "/api/historical_six_nations", rc: "/api/historical_rugby_championship",
};

function tacticsPickerHtml(prefix, label) {
  // Label-above-select cards in a responsive grid (same `auto-fill`
  // convention every other grid in this project already uses), not inline
  // label+select pairs crammed into one flex row - the user's own reported
  // "estetikten yoksun" complaint: the old layout looked fine at full
  // width but turned into an ugly cramped stack once the Team management
  // column narrowed to half the screen.
  const axis = (id, title, options) => `
    <label class="tactics-axis">
      <span class="muted">${title}</span>
      <select id="${prefix}-${id}">
        <option value="">Auto (squad decides)</option>
        ${options.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}
      </select>
    </label>`;
  return `
    <div class="tactics-panel">
      <h5>${label} tactics</h5>
      <div class="tactics-grid">
        ${axis("attack-shape", "Attack", [["forward_heavy", "Forward-heavy"], ["balanced", "Balanced"], ["backs_heavy", "Backs-heavy"]])}
        ${axis("defensive-style", "Defense", [["blitz", "Blitz"], ["balanced", "Balanced"], ["drift", "Drift"]])}
        ${axis("kick-tendency", "Playing style", [["kick_heavy", "Kick-heavy"], ["balanced", "Balanced"], ["ball_in_hand", "Ball-in-hand"]])}
        ${axis("kick-style", "Preferred kick type", [["grubber", "Grubber"], ["chip", "Chip"], ["cross_field", "Cross-field"], ["box_kick", "Box kick"]])}
      </div>
    </div>`;
}

// A side the current user doesn't control (an AI/auto-drafted opponent in
// Tournament/Season mode) used to leave this whole grid column blank when
// the other side showed a full tactics card - a visibly lopsided, "the two
// sides don't look symmetric" layout (the user's own reported feedback).
// Same card shape as `.tactics-panel`, just a short, honest explanation
// instead of controls - keeps both columns the same visual weight.
function aiControlledPanelHtml(name) {
  return `<div class="tactics-panel">
    <h5>${name} tactics</h5>
    <p class="muted" style="margin:0">AI-controlled - plays its own gameplan, derived live from this squad's real attributes (not editable here).</p>
  </div>`;
}

function readTactics(prefix) {
  const read = (id, axis, out) => {
    const el = document.getElementById(`${prefix}-${id}`);
    const v = el ? el.value : "";
    if (v) out[axis] = v;
  };
  const out = {};
  read("attack-shape", "attack_shape", out);
  read("defensive-style", "defensive_style", out);
  read("kick-tendency", "kick_tendency", out);
  read("kick-style", "kick_style", out);
  return out;
}

// Manager-controls pass: a named, bounded "get the ball more often"
// preference for one of this team's own starting XV - a single bounded
// additive nudge to the engine's one ball-carrier pick
// (`FAVORED_PLAYER_WEIGHT_BOOST`/`_pick_try_scorer`), never a guarantee.
// `lineup` is the team's finalized starting XV (15 real names) - defaults
// to "(none)" so nothing changes unless a manager actually picks someone.
function favoredPlayerPickerHtml(prefix, lineup) {
  const options = (lineup || []).map(s => `<option value="${s.name}">${s.name} (${s.position})</option>`).join("");
  return `
    <label class="tactics-axis">
      <span class="muted">Favor a player</span>
      <select id="${prefix}-favored-player">
        <option value="">(none)</option>
        ${options}
      </select>
    </label>`;
}

function readFavoredPlayer(prefix) {
  const el = document.getElementById(`${prefix}-favored-player`);
  return el && el.value ? el.value : "";
}

async function boot() {
  renderEngineSwitch();
  POSITIONS = await api("/api/positions");
  UNIONS = await api("/api/unions");
  try {
    const clubData = await api("/api/clubs");
    CLUB_LEAGUES = clubData.leagues || [];
  } catch (e) {
    CLUB_LEAGUES = [];
  }
  try {
    const logoData = await api("/api/logos");
    LOGOS = logoData.logos;
    NAME_TO_CODE = logoData.name_to_code;
    TEAM_COLORS = logoData.colors || {};
    KIT_PATTERNS = logoData.patterns || {};
    TEAM_AWAY_COLORS = logoData.away_colors || {};
  } catch (e) {
    LOGOS = {}; NAME_TO_CODE = {}; TEAM_COLORS = {}; KIT_PATTERNS = {}; TEAM_AWAY_COLORS = {}; // visual nicety, never blocks the app
  }
  try {
    COMPETITION_LOGOS = (await api("/api/competition_logos")).logos || {};
  } catch (e) {
    COMPETITION_LOGOS = {}; // visual nicety, never blocks the app
  }
  try {
    TROPHY_IMAGES = (await api("/api/trophy_images")).images || {};
  } catch (e) {
    TROPHY_IMAGES = {}; // visual nicety, never blocks the app
  }
  try {
    PITCH_AD_BOARDS = (await api("/api/pitch_ad_boards")).boards || {};
  } catch (e) {
    PITCH_AD_BOARDS = {}; // visual nicety, never blocks the app
  }
  // Draft Cup is a fictional trophy (the squads themselves are random, not
  // a real competition) - its artwork is a static file, not something
  // `/api/trophy_images` researches/fetches like every other entry here.
  TROPHY_IMAGES.draft_cup = "/logos/draft_cup.png";
  setupBackgroundPhoto(); // fire-and-forget, a visual nicety, never blocks boot
  updateClassicMatchCount(); // fire-and-forget, a label nicety, never blocks boot

  navReset();
  applyNiceGridColumns(document.getElementById("mode-select-cards"), 6);
  document.getElementById("mode-friendly").onclick = enterFriendlyMode;
  document.getElementById("mode-tournament").onclick = enterTournamentMode;
  document.getElementById("mode-draft").onclick = enterDraftMode;
  document.getElementById("mode-season").onclick = enterSeasonMode;
  document.getElementById("mode-classic-matches").onclick = enterClassicMatchesMode;
  document.getElementById("mode-draft-cup").onclick = enterDraftCupMode;
  // Extras card removed from the main menu grid - reachable only via the
  // header's top-right Extras shortcut now (see app_engine_choice.js).

  document.getElementById("run-match").onclick = async () => {
    const seedRaw = document.getElementById("seed").value;
    const status = document.getElementById("run-status");
    const seed = seedRaw ? parseInt(seedRaw, 10) : null;
    // Who controls each side: "human" (today's default, full manual control -
    // tactics/substitutions/penalty decisions) or "ai" (fully automatic, same
    // mechanism Draft/Tournament mode's own AI side already uses - not in
    // `allowSubsFor`/`decisionTeams`, so it never gets a tactics picker or a
    // "Substitute..." control, and any pending penalty auto-resolves). If
    // BOTH sides are AI, `allowSubsFor="none"` matches neither "home" nor
    // "away" (and isn't null/undefined), so `renderLiveMatchState`'s own
    // existing `homeSubsAllowed`/`awaySubsAllowed` checks already come out
    // false for both sides with zero further code changes needed there -
    // this becomes a pure spectate: live paced reveal, no controls at all.
    const homeIsAi = document.getElementById("friendly-home-control").value === "ai";
    const awayIsAi = document.getElementById("friendly-away-control").value === "ai";
    let allowSubsFor;
    if (homeIsAi && awayIsAi) allowSubsFor = "none";
    else if (homeIsAi) allowSubsFor = "away";
    else if (awayIsAi) allowSubsFor = "home";
    else allowSubsFor = null;
    const decisionTeams = [];
    if (!homeIsAi) decisionTeams.push(homeBuilder.name);
    if (!awayIsAi) decisionTeams.push(awayBuilder.name);
    setStatus(status, "simulating...");
    try {
      document.getElementById("report").innerHTML = "";
      // Phase 1 of the global engine switch (index.html's header toggle,
      // app_engine_choice.js) - Friendly match was the first mode wired to
      // it; see `app_engine_choice.js`'s own header comment for which other
      // modes Phase 2 later added.
      if (getSelectedEngine() === "spatial") {
        const manualControl = [];
        if (!homeIsAi) manualControl.push("home");
        if (!awayIsAi) manualControl.push("away");
        await startFriendlySpatialMatch(homeBuilder.teamId, awayBuilder.teamId, seed, manualControl, wireFriendlyMonteCarloPanel);
      } else {
        await startLiveMatch(
          homeBuilder.teamId, awayBuilder.teamId, seed, "live-match-area", allowSubsFor, undefined, undefined,
          decisionTeams, undefined, undefined, wireFriendlyMonteCarloPanel,
        );
      }
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

