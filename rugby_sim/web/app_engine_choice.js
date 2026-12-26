// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Global old-vs-spatial engine switch (Phase 1: Friendly match) =====================
// Persisted client-side choice of which match engine plays a live match the
// user personally starts and watches - "old" (the original MatchEngine,
// every mode's existing behavior) or "spatial" (the newer per-player
// positional SpatialSimulation, rugby_sim/engine/spatial/). Mirrors
// app_extras.js's Trophy Cabinet localStorage pattern. Defaults to "old" so
// no existing behavior changes until a user actually touches the switch.
//
// Background/AI-vs-AI auto-simmed fixtures (Tournament/Season fixture
// auto-sim, Tournament/Season's own live-match-preview) are NOT affected by
// this setting - they always use the old engine regardless of this choice
// (tournament.py is untouched by this feature).
//
// Phase 2 wired this into every mode that plays a real `my_team`/human
// fixture (Tournament, Season, Draft, Draft Cup, Classic Matches), on top
// of Phase 1's Friendly match - each mode's own match-start call site reads
// this (see app_live_match.js's `startSpatialModeMatch`,
// api_tournament.py/api_season.py's own `pause_hook`). Auto-simmed AI-vs-AI
// fixtures within those modes (every OTHER fixture in a tournament/season)
// are still untouched - always the old engine, regardless of this choice.
//
// The Friendly/Draft "Monte Carlo what-if" comparison (the human's OWN
// two lineups, run many times) DOES now follow this switch - see
// `clampMonteCarloRuns()` below and `spatial_monte_carlo.py` - since,
// unlike the background auto-sim cases above, it's previewing the exact
// matchup the user is about to actually play.
const ENGINE_CHOICE_STORAGE_KEY = "whatif_rugby_engine_choice_v1";

function getSelectedEngine() {
  try {
    const v = localStorage.getItem(ENGINE_CHOICE_STORAGE_KEY);
    return v === "spatial" ? "spatial" : "old";
  } catch (e) {
    return "old"; // localStorage unavailable - always falls back to the old engine
  }
}

// Mirrors `spatial_monte_carlo.py`'s MAX_SPATIAL_MONTE_CARLO_RUNS (16) - a
// real match there costs ~45s even after optimization, and running several
// concurrently gets slower per-match from real CPU contention (confirmed by
// measurement, not assumed), so a default 8-run batch takes ~85-90s wall
// clock and the 16-run max takes ~170s - far slower and far smaller-sample
// than the Old Engine's (300 max / 100 default, ~27s).
const SPATIAL_MAX_MONTE_CARLO_RUNS = 16;

function clampMonteCarloRuns(n, engine) {
  return engine === "spatial" ? Math.max(1, Math.min(n, SPATIAL_MAX_MONTE_CARLO_RUNS)) : n;
}

function setSelectedEngine(engine) {
  const value = engine === "spatial" ? "spatial" : "old";
  try {
    localStorage.setItem(ENGINE_CHOICE_STORAGE_KEY, value);
  } catch (e) {
    // localStorage unavailable (private browsing, quota, etc.) - the choice
    // just won't persist across a reload, never a broken page.
  }
  renderEngineSwitch();
  renderActiveEngineNote();
}

function engineLabel(engine) {
  return engine === "spatial" ? "Spatial Engine" : "Old Engine";
}

// Header switch - lives in index.html's <header>, (re)built on boot and
// whenever the choice changes so its own active/inactive styling stays in
// sync. An "Extras" shortcut sits to its left so the demo/Trophy Cabinet
// screen (where both engines' sandboxes live) is reachable from anywhere.
function renderEngineSwitch() {
  const el = document.getElementById("engine-switch");
  if (!el) return;
  const current = getSelectedEngine();
  el.innerHTML = `
    <button type="button" id="engine-switch-extras-btn">Extras</button>
    <button type="button" class="${current === "old" ? "active" : ""}" data-engine="old">Old Engine</button>
    <button type="button" class="${current === "spatial" ? "active" : ""}" data-engine="spatial">Spatial Engine</button>`;
  el.querySelectorAll("button[data-engine]").forEach(btn => {
    btn.onclick = () => setSelectedEngine(btn.dataset.engine);
  });
  document.getElementById("engine-switch-extras-btn").onclick = enterExtrasMode;
}

// Per-screen "which engine is active" status line placeholders - a mode's
// onShow should just call `renderActiveEngineNote()` once its own
// `<p id="...-engine-status">` already exists in the DOM; this list is also
// what `setSelectedEngine` refreshes so a note stays correct if the switch
// is clicked while that screen happens to be visible. Grows as more modes
// get integrated with the engine switch in later rounds.
const ENGINE_STATUS_ELEMENT_IDS = [
  "friendly-engine-status", "extras-engine-status",
  "draft-engine-status", "draft-cup-engine-status", "tournament-engine-status",
  "season-engine-status", "classic-matches-engine-status",
];

function renderActiveEngineNote() {
  const text = `Currently active engine: ${engineLabel(getSelectedEngine())}`;
  ENGINE_STATUS_ELEMENT_IDS.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  });
}
