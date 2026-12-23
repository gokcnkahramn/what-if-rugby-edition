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
// auto-sim, Monte Carlo preview) are NOT affected by this setting - they
// always use the old engine regardless of this choice (tournament.py,
// monte_carlo.py are untouched by this feature).
//
// Phase 1 only wires this into Friendly match - other modes (Tournament,
// Draft, Season, Classic Matches, Draft Cup) still always use the old
// engine for now, even if "Spatial Motor" is selected here, until each is
// integrated in a later round.
const ENGINE_CHOICE_STORAGE_KEY = "whatif_rugby_engine_choice_v1";

function getSelectedEngine() {
  try {
    const v = localStorage.getItem(ENGINE_CHOICE_STORAGE_KEY);
    return v === "spatial" ? "spatial" : "old";
  } catch (e) {
    return "old"; // localStorage unavailable - always falls back to the old engine
  }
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
const ENGINE_STATUS_ELEMENT_IDS = ["friendly-engine-status", "extras-engine-status"];

function renderActiveEngineNote() {
  const text = `Currently active engine: ${engineLabel(getSelectedEngine())}`;
  ENGINE_STATUS_ELEMENT_IDS.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  });
}
