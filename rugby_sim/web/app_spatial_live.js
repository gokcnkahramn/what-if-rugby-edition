// Split out of app_spatial_demo.js - loaded via <script> tags in index.html, same shared global scope.
// ===================== Phase 7.8: event-paced spatial match highlights =====================
// Replaces the old bare-colored-dot continuous-polling presentation
// (`renderSpatialDemoState` in app_spatial_demo.js, still defined there and
// still backed by its own still-intact `/api/spatial_demo/start`+`/state`
// routes, just no longer what this screen's buttons call) with a
// presentation that matches the real "Animation test" dot-animation screen
// (`app_classic_matches.js`'s `renderExperimentalMatch`) as closely as
// possible: a broadcast scoreboard (`broadcastScoreboardHtml`), real
// jersey-colored position-labeled dots (`playerDotMarkup`/
// `resolveTeamColors`), and a one-event-at-a-time paced commentary line -
// all reused directly from app_live_match.js/app_core.js, not reimplemented.
//
// The one deliberate difference from the Animation test reference (per the
// user's own explicit direction): instead of synthesizing a formation per
// drive event (`computeExperimentalPlayerPositions`, built for
// `match_engine.py`'s coarse zone/side abstraction), each highlighted event
// here plays back a short window of REAL recorded per-tick agent positions
// from the spatial engine's own actual simulation - there is nothing to
// synthesize, the engine already produces real continuous coordinates every
// tick. And instead of watching the full continuous 80-minute simulation
// (impractical to sit through, and it would put the engine's own honestly-
// documented high tackle/ruck/scrum volume - see SPATIOTEMPORAL.md's Phase 8
// entry - front and center), the full match is run to completion server-side
// first (`/api/spatial_demo/highlights/start`, a background job - a full
// 72000-tick match takes ~40s of real CPU time, measured directly, too long
// for one blocking request), then only a curated, genuinely notable event
// vocabulary is paged through (see `NOTABLE_EVENT_TYPES` in
// `api_spatial_demo.py`) - the much higher-volume pass/tackle/ruck events
// are used only to reconstruct the real position windows, never shown as
// their own highlight or as a raw count anywhere on this screen.

// Same metre-based field dimensions as the old bare-dot demo
// (rugby_sim/engine/spatial/constants.py) - the spatial engine's pitch is
// 120m x 70m (10m in-goal + 100m pitch + 10m in-goal, 70m wide), scaled into
// the shared pitch SVG's `viewBox="0 0 150 100"` convention (see
// app_live_match.js's `pitchFrameSvg`/`ZONE_X` comments) so the real
// recorded coordinates render on the exact same pitch diagram markup real
// match screens use.
//
// Fix round (2026-12-20, user-reported "tries aren't scored at the correct
// spot on the pitch"): a naive single-ratio linear scale (x/120*150) does
// NOT line up with where `pitchFrameSvg` actually draws the try lines -
// `ZONE_X.home_tryline`/`away_tryline` are 8/142 (NOT 120*(10/120)=12.5 and
// 120*(110/120)=137.5), because that diagram draws its in-goal areas
// disproportionately narrow relative to the 100m-try-line-to-try-line pitch
// (a deliberate `ZONE_X` choice for `match_engine.py`'s own zone model, see
// its comment) - so a real try-scoring agent's x=10m (the engine's own
// `HOME_TRY_LINE_X`) rendered at svg-x=12.5 appeared 4.5 units INSIDE the
// in-goal rect that's actually drawn starting at svg-x=8, i.e. visibly past
// where the try line itself is drawn. Fixed with a piecewise-linear mapping
// using the exact same three anchor segments `ZONE_X`'s own in-goal rects
// imply (0m->0, 10m->8, 110m->142, 120m->150), so a recorded (x,y) now
// lines up exactly with the try line/in-goal rect this same shared SVG
// frame draws. The y-axis needed no equivalent fix - `pitchHashMarksSvg`'s
// own 5m/15m hash-mark rows already use the same single-ratio y/70*100
// scale this file always used.
const SPATIAL_LIVE_FIELD_Y_MAX = 70;
function spatialLiveToViewX(x) {
  if (x <= 10) return (x / 10) * 8;
  if (x >= 110) return 142 + ((x - 110) / 10) * 8;
  return 8 + ((x - 10) / 100) * (142 - 8);
}
// Was a plain `(y / 70) * 100` - now routed through the shared
// `pitchTouchlineY` (app_live_match.js, loaded before this file), which
// anchors to the actual drawn touchline (`PITCH_PLAY_MARGIN` in from the
// true SVG edge) instead of y=0, so a real agent/ball position AT the
// touchline (y=0 or y=70) renders at the touchline line, inside the new
// gap, instead of underneath/behind the perimeter ad board.
// Fix round (2026-12-26, user-reported "hala sınırı aşıyorlar" even after
// widening the ad-board gap): that gap only moved the drawn touchline LINE
// in from the ad board - a real agent genuinely standing at the touchline
// (y=0/`SPATIAL_LIVE_FIELD_Y_MAX`) still mapped its marker's CENTER onto
// that exact line, so the marker's own radius (`PITCH_DOT_RADIUS`,
// app_live_match.js) still visibly crossed it either way. Passing the dot's
// radius through as `pitchTouchlineY`'s `extraInset` maps real positions
// into a slightly narrower band than where the line itself is drawn, so a
// touchline-standing agent's marker EDGE (not its center) lands on the line.
function spatialLiveToViewY(y) {
  if (y <= SPATIAL_LIVE_FIELD_Y_MAX / 2) return pitchTouchlineY(y, PITCH_DOT_RADIUS);
  return 100 - pitchTouchlineY(SPATIAL_LIVE_FIELD_Y_MAX - y, PITCH_DOT_RADIUS);
}

// How long each captured real-position frame is held before the next one
// takes over (frames are recorded ~every 0.33s of sim time server-side -
// see `SNAPSHOT_EVERY_N_TICKS` in api_spatial_demo.py - so this doesn't need
// to exactly match that; it's just how briskly the client stages through
// them, with `spatialLivePaint`'s own per-dot lerp smoothing the gaps the
// same way `experimentalPaint` does for the Animation test reference).
const SPATIAL_LIVE_FRAME_INTERVAL_MS = 260;
// How long a revealed event's commentary line/scoreboard stays as the
// current one before advancing to the next highlight - same pacing feel as
// the Animation test reference's own `EXPERIMENTAL_EVENT_INTERVAL_MS`.
const SPATIAL_LIVE_EVENT_INTERVAL_MS = 1800;

// Phase 7.16: highlight types that are a kick at a fixed spot - get a
// kick-spot ring on the ball and (when the event names one) a kicker
// highlight, instead of rendering identically to every other highlight type.
const KICK_HIGHLIGHT_TYPES = new Set(["penalty_kick", "penalty_tap_and_go", "drop_goal", "conversion"]);

let spatialLiveState = null;
let spatialLiveHighlightsPollTimer = null;

function stopSpatialLiveHighlights() {
  if (spatialLiveHighlightsPollTimer) {
    clearTimeout(spatialLiveHighlightsPollTimer);
    spatialLiveHighlightsPollTimer = null;
  }
  if (spatialLiveState) {
    clearInterval(spatialLiveState.eventTimer);
    cancelAnimationFrame(spatialLiveState.rafId);
    for (const t of spatialLiveState.frameTimers || []) clearTimeout(t);
    spatialLiveState = null;
  }
}

// Shared by both entry points (the fixed-demo-teams button and the
// "play your own team" flow below) - `teamIds`/`tactics` are omitted for
// the plain demo (falls back to the two hardcoded ENGLAND_SAMPLE sides,
// same as the old bare-dot demo's own default).
async function startSpatialLiveHighlights(areaId, teamIds, tactics) {
  stopSpatialLiveHighlights();
  const area = document.getElementById(areaId);
  area.innerHTML = `<p class="muted">Simulating the full 80-minute match server-side... this
    takes up to about a minute (the spatial engine's own per-tick cost over a full match is
    genuinely this heavy) - the highlight reel will start playing as soon as it's ready.</p>`;

  let startData;
  try {
    startData = await api("/api/spatial_demo/highlights/start", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(Object.assign({seed: Math.floor(Math.random() * 100000)}, teamIds || {}, tactics || {})),
    });
  } catch (e) {
    showError(area, "Error: " + (e.message || e));
    return;
  }
  const jobId = startData.job_id;

  const poll = async () => {
    let data;
    try {
      data = await api(`/api/spatial_demo/highlights/${jobId}`);
    } catch (e) {
      showError(area, "Error: " + (e.message || e));
      return;
    }
    if (data.status === "running") {
      spatialLiveHighlightsPollTimer = setTimeout(poll, 1200);
      return;
    }
    if (data.status === "error") {
      showError(area, "Error: " + (data.error || "unknown error"));
      return;
    }
    renderSpatialLiveHighlights(areaId, data);
  };
  poll();
}

function spatialLiveActiveCardsFor(shownHighlights, side, currentMinute) {
  const cards = [];
  for (const h of shownHighlights) {
    if (h.type !== "card" || h.team !== side) continue;
    if (h.card_type === "red") {
      cards.push({type: "red"});
    } else {
      const remaining = 10 - (currentMinute - h.minute);
      if (remaining > 0) cards.push({type: "yellow", remaining});
    }
  }
  return cards;
}

function renderSpatialLiveHighlights(areaId, data) {
  stopSpatialLiveHighlights();
  const area = document.getElementById(areaId);
  const colors = resolveTeamColors(data.home_name, data.away_name);
  const idPrefix = areaId + "-live";
  area.innerHTML = `
    <div id="${idPrefix}-sb-wrap"></div>
    <p class="muted" id="${idPrefix}-event-text">Kickoff.</p>
    ${pitchSvgHtml(idPrefix + "-pitch", undefined, colors)}`;
  const dotsGroup = document.getElementById(idPrefix + "-pitch-dots");
  const sbWrapEl = document.getElementById(idPrefix + "-sb-wrap");
  const textEl = document.getElementById(idPrefix + "-event-text");

  const highlights = data.highlights || [];
  const state = {
    current: {}, targets: {}, frameTimers: [], speedFactors: {},
    eventTimer: null, rafId: null,
  };
  spatialLiveState = state;

  function paintScoreboard(cursor) {
    const shown = highlights.slice(0, cursor);
    const last = shown.length ? shown[shown.length - 1] : null;
    const minute = last ? last.minute : 1;
    const cfg = {
      homeName: data.home_name, awayName: data.away_name,
      homeCode: data.home_short_code, awayCode: data.away_short_code,
      scoreHome: last ? last.score_home : 0, scoreAway: last ? last.score_away : 0,
      minute,
      homeTries: shown.filter(h => h.type === "try" && h.team === "home").length,
      awayTries: shown.filter(h => h.type === "try" && h.team === "away").length,
      activeCardsHome: spatialLiveActiveCardsFor(shown, "home", minute),
      activeCardsAway: spatialLiveActiveCardsFor(shown, "away", minute),
      competitionLogoSrc: null,
    };
    sbWrapEl.innerHTML = broadcastScoreboardHtml(cfg, idPrefix + "-sb");
  }

  function applyFrameToTargets(frame) {
    const next = {};
    for (const a of frame.agents) {
      next[a.name] = {
        x: spatialLiveToViewX(a.x), y: spatialLiveToViewY(a.y),
        isHome: a.isHome, position: a.position, rating: a.rating,
      };
    }
    next.ball = {x: spatialLiveToViewX(frame.ball.x), y: spatialLiveToViewY(frame.ball.y)};
    state.targets = next;
  }

  function snapToFrame(frame) {
    applyFrameToTargets(frame);
    for (const key of Object.keys(state.targets)) {
      state.current[key] = {x: state.targets[key].x, y: state.targets[key].y};
    }
  }

  function scheduleHighlightFrames(h) {
    for (const t of state.frameTimers) clearTimeout(t);
    state.frameTimers = [];
    const frames = h.frames || [];
    frames.forEach((f, i) => {
      state.frameTimers.push(setTimeout(() => applyFrameToTargets(f), i * SPATIAL_LIVE_FRAME_INTERVAL_MS));
    });
  }

  let cursor = 0;
  function revealNext() {
    if (cursor >= highlights.length) {
      clearInterval(state.eventTimer);
      if (textEl) {
        textEl.textContent = `Full time - ${data.home_name} ${data.final_score_home} - ` +
          `${data.final_score_away} ${data.away_name}. Referee: ${data.referee_name || "-"}.`;
      }
      return;
    }
    const h = highlights[cursor];
    state.currentHighlight = h;
    scheduleHighlightFrames(h);
    if (textEl) textEl.textContent = `${h.minute}' - ${h.text}`;
    cursor++;
    paintScoreboard(cursor);
  }

  if (highlights.length && highlights[0].frames && highlights[0].frames.length) {
    snapToFrame(highlights[0].frames[0]);
  }
  paintScoreboard(0);
  if (!highlights.length) {
    if (textEl) textEl.textContent = "No notable events in this match (a quiet, low-scoring, card-free 80 minutes) - full time.";
  } else {
    revealNext();
    state.eventTimer = setInterval(revealNext, SPATIAL_LIVE_EVENT_INTERVAL_MS);
  }

  // Same deterministic-per-dot-speed + idle-wobble trick as
  // `experimentalDotSpeedFactor` (app_classic_matches.js), reimplemented
  // here rather than shared across files - keeps this screen's pacing
  // (shorter per-frame interval, real recorded windows) independently
  // tunable from the Animation test reference's own synthetic-formation
  // pacing, without the two screens fighting over one shared constant.
  function spatialLiveDotSpeedFactor(key) {
    if (state.speedFactors[key]) return state.speedFactors[key];
    let h = 0;
    for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) >>> 0;
    const f = 0.1 + (h % 1000) / 1000 * 0.08;
    state.speedFactors[key] = f;
    return f;
  }

  function loop() {
    for (const key of Object.keys(state.targets)) {
      const tgt = state.targets[key];
      const cur = state.current[key] || (state.current[key] = {x: tgt.x, y: tgt.y});
      const factor = key === "ball" ? 0.22 : spatialLiveDotSpeedFactor(key);
      cur.x += (tgt.x - cur.x) * factor;
      cur.y += (tgt.y - cur.y) * factor;
    }
    // Phase 7.16: for a kick-type highlight (penalty/drop-goal/conversion),
    // highlight the kicker's own dot (when the event records one - not every
    // kick type does) and ring the ball's own position as the kick spot,
    // using the same highlight-ring primitive the live-controlled screen's
    // substitution/celebration cues use - no separate visual language.
    const h = state.currentHighlight;
    const isKickHighlight = h && KICK_HIGHLIGHT_TYPES.has(h.type);
    const playersHtml = Object.keys(state.targets).filter(k => k !== "ball").map(key => {
      const tgt = state.targets[key];
      const pos = state.current[key];
      if (!pos) return "";
      const highlightColor = (isKickHighlight && h.kicker === key) ? "#ff1744" : undefined;
      return playerDotMarkup({name: key, position: tgt.position, isHome: tgt.isHome, x: pos.x, y: pos.y, highlightColor, rating: tgt.rating}, colors);
    }).join("");
    const ballPos = state.current.ball;
    const kickSpot = (isKickHighlight && ballPos)
      ? `<circle cx="${ballPos.x}" cy="${ballPos.y}" r="3.2" fill="none" stroke="#ff1744" stroke-width="0.5" stroke-dasharray="1,1"/>`
      : "";
    dotsGroup.innerHTML = playersHtml + kickSpot + (ballPos ? ballDotMarkup(ballPos) : "");
    state.rafId = requestAnimationFrame(loop);
  }
  loop();
}
