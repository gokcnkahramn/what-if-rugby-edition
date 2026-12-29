// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Live (pausable) single match =====================

async function startLiveMatch(homeTeamId, awayTeamId, seed, boxId, allowSubsFor, reportTargetId, tactics, decisionTeams, onFinished, competitionKey, monteCarloHandler) {
  const state = await api("/api/match/live/start", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      home_team_id: homeTeamId, away_team_id: awayTeamId, seed, tactics, decision_teams: decisionTeams,
      pre_match: true, // see `renderPreMatchScreen` - every mode gets a real kickoff screen now
    }),
  });
  renderLiveMatchState(state, onFinished, boxId, allowSubsFor, reportTargetId, undefined, competitionKey, monteCarloHandler);
}

// Phase 1 of the global engine switch (index.html's header toggle,
// app_engine_choice.js): when "Spatial Motor" is selected, Friendly match's
// "Run match" button calls this instead of `startLiveMatch` above. Builds a
// real `/api/spatial_demo/start` session for the SAME two registered teams
// Friendly match already built (`homeBuilder.teamId`/`awayBuilder.teamId`),
// and renders it via the generalized live-controlled-match controller
// (`startSpatialControlledSession`/`renderSpatialControlledMatch`,
// app_spatial_demo.js) - the same one the Extras "Live-controlled match"
// demo uses, mounted into Friendly match's own `live-match-area` instead of
// the demo screen's `spatial-match-area`.
//
// Known Phase 1 limitations (both engines stay, this is the first mode to
// validate the switch mechanism - not full parity yet):
// - No pre-match tactics picker for this flow yet (home plays a balanced
//   stance; "Apply tactics change" mid-match is a harmless no-op with
//   nothing to read tactics from) - the old engine's Friendly match still
//   has its full tactics UI, unaffected.
// - The manager-controls panel (pause/resume/substitute/swap/apply tactics)
//   only ever manages the "home" side, same limitation the Extras demo
//   screen already has - if the away side is the human-controlled one, its
//   own penalties still correctly pause for a real decision (it's included
//   in `manual_control`), but there's no sub/swap UI for it yet.
// - No full box-score report at full time, only the final score (see
//   `renderFriendlySpatialFinishedReport` below) - the spatial engine's
//   `_team_stats_json`-equivalent isn't wired into this flow yet.
function startFriendlySpatialMatch(homeTeamId, awayTeamId, seed, manualControl, monteCarloHandler) {
  document.getElementById("report").innerHTML = "";
  return startSpatialModeMatch(
    homeTeamId, awayTeamId, seed, manualControl,
    "live-match-area", "spatial-controlled-friendly", renderFriendlySpatialFinishedReport,
    undefined, monteCarloHandler, "report",
  );
}

// Phase 2 of the global engine switch: the same spatial-session wiring
// Friendly match (above) pioneered, generalized so every other mode's own
// "play a real match" button can reuse it with its own mount point/DOM-id
// prefix/finished-callback instead of duplicating `startSpatialControlledSession`
// call boilerplate per mode.
function startSpatialModeMatch(homeTeamId, awayTeamId, seed, manualControl, mountId, idPrefix, onFinished, competitionKey, monteCarloHandler, reportTargetId) {
  return startSpatialControlledSession({
    seed: (seed === null || seed === undefined) ? Math.floor(Math.random() * 100000) : seed,
    home_team_id: homeTeamId,
    away_team_id: awayTeamId,
    manual_control: manualControl,
  }, {mountId, idPrefix, onFinished, competitionKey, monteCarloHandler, reportTargetId});
}

function renderFriendlySpatialFinishedReport(data) {
  const s = data.state;
  document.getElementById("live-match-area").innerHTML = "";
  document.getElementById("report").innerHTML = `
    <h3>Full time</h3>
    <p>${s.home_name} <strong>${s.score_home} - ${s.score_away}</strong> ${s.away_name}</p>
    <p class="muted">Spatial-engine Friendly matches don't have a full box-score report yet (Phase 1 of
      the global engine switch) - only the final score is shown here. Switch to "Old Engine" above for
      the full stats report the old engine already gives.</p>`;
}

// Builds a `MatchResult`-shaped-enough object (just the fields every
// existing mode's own `onFinished`/outcome handler actually reads:
// `score_home`/`score_away`/`scoreline`) out of a finished spatial-session
// `/state` payload, so Draft/Draft Cup's existing old-engine-shaped result
// handling works unchanged against a spatial match too - mirrors
// `MatchResult.scoreline()` in `engine/match_engine.py` exactly.
function spatialStateToResultLike(data) {
  const s = data.state;
  return {
    score_home: s.score_home,
    score_away: s.score_away,
    scoreline: `${s.home_name} ${s.score_home} - ${s.score_away} ${s.away_name}`,
  };
}

// `allowSubsFor`: null/undefined = both sides can substitute (a single
// friendly, where the user built both teams themselves); "home"/"away"
// restricts the "Substitute..." control to just that side (an interactive
// tournament fixture, where the opponent is an auto-drafted/CPU side the
// user shouldn't get to make substitution calls for).
let liveBenchSortDir = "desc";
// Mid-match "swap positions" selection in progress - null, or
// {side, position} for the first of the two on-field players picked so far
// (see `liveLineupTable`/`wireSwapButtons`). Reset whenever the lineup
// re-renders (a new state object) so a stale pending swap from a previous
// checkpoint/side can never leak into a later render.
let pendingSwap = null;

// Position fit and match condition are two separate numbers, never combined
// into one - `natural_fit` (how good a player is at their own normal job)
// comes from `Player.rating_at` and never changes mid-match; `condition` is
// the engine's own live in-match stamina (0-100, see
// `MatchEngine.condition_for`) and ticks down as the match goes on. Both are
// shown side by side here so it's clear which is which.
// `live_rating` is a third, distinct number: a FIFA/Sofascore-style
// PERFORMANCE rating built entirely from what this player has actually done
// in the match so far (tries, carries, tackles, turnovers, ... - see
// `MatchEngine.match_rating_for`/`PlayerMatchStats.rating10`) - deliberately
// NEVER their underlying ability/fit. Bench players don't get one (see
// `_bench_json`'s docstring in webapp.py), so the bench text below stays
// fit/condition only.
// Staged ("pending") lineup changes made by dragging on the pitch view
// below (or, once wired, the old Substitute.../Swap positions... buttons) -
// nothing here ever calls the API. A "Save team" button later replays the
// queued actions, in order, against the existing `/substitute`/`/swap`
// endpoints; "Discard changes" just empties the queue. Keyed by
// session+minute+side so a genuinely NEW checkpoint (a real server-side
// state change, e.g. after Resume play) starts with a clean queue, while a
// same-checkpoint re-render (sort toggle, another drag) keeps it.
let livePendingActions = {};
function livePendingKeyFor(state, side) { return `${state.session_id}|${state.minute}|${side}`; }
function pendingActionsFor(state, side) { return livePendingActions[livePendingKeyFor(state, side)] || []; }
function addPendingAction(state, side, action) {
  const key = livePendingKeyFor(state, side);
  (livePendingActions[key] = livePendingActions[key] || []).push(action);
}
function clearPendingActions(state, side) { delete livePendingActions[livePendingKeyFor(state, side)]; }
function hasAnyPendingActions(state) {
  return pendingActionsFor(state, "home").length > 0 || pendingActionsFor(state, "away").length > 0;
}

// Replays the queued pending actions on top of the server's own
// last-confirmed lineup/bench, purely as a local preview - mirrors exactly
// what `apply_substitution`/`swap_positions` do (move one row between
// lineup/bench, or exchange two lineup rows' positions), so what's shown
// here matches what "Save team" will actually produce once replayed for
// real.
function previewLineupFor(state, side) {
  const lineup = state[side].lineup.map(p => ({...p}));
  const bench = state[side].bench.map(p => ({...p}));
  for (const action of pendingActionsFor(state, side)) {
    if (action.type === "substitute") {
      const idx = lineup.findIndex(p => p.position === action.position);
      const benchIdx = bench.findIndex(p => p.id === action.benchPlayerId);
      if (idx === -1 || benchIdx === -1) continue;
      const goingOff = lineup[idx];
      lineup[idx] = {...bench[benchIdx], position: action.position};
      bench[benchIdx] = goingOff;
    } else if (action.type === "swap") {
      const idxA = lineup.findIndex(p => p.position === action.positionA);
      const idxB = lineup.findIndex(p => p.position === action.positionB);
      if (idxA === -1 || idxB === -1) continue;
      const a = lineup[idxA], b = lineup[idxB];
      lineup[idxA] = {...b, position: action.positionA};
      lineup[idxB] = {...a, position: action.positionB};
    }
  }
  return {lineup, bench};
}

// A Draft-Cup-style on-field pitch view for live-match team management
// (user: "draft cup'taki gibi saha üzerinde mi görsel takımı... sahada
// dursun") - an ordinary `pitchFrameSvg()` pitch with an absolutely
// positioned HTML overlay div per position (not SVG - plain HTML elements
// support drag-and-drop far more consistently across browsers). The
// overlay's percentage coordinates come straight from `TEAM_SHEET_FORMATION`
// (x/150, y/100) - the SVG's own `viewBox="0 0 150 100"` and its rendered
// `aspect-ratio: 3/2` CSS are exactly the same 3:2 ratio, so there's no
// distortion to correct for. Bench chips (each showing the player's OWN
// natural position, per the user's explicit request) sit below, also
// draggable. All of it is a PREVIEW only - see `previewLineupFor` - the
// existing click-based Substitute.../Swap positions... buttons (rendered
// separately by `liveLineupTable` right below this) are kept as a fallback,
// per the user's "en kolay o şekilde olur".
// Condition thresholds purely for the pitch marker's own color - no new
// numbers, just flagging the SAME `condition` value the lineup/bench
// already show once it's low enough to be worth a glance before deciding
// whether to substitute that player.
function conditionWarningClass(cond) {
  if (cond === undefined) return "";
  if (cond < 40) return " cond-critical";
  if (cond < 60) return " cond-low";
  return "";
}

// FIFA-style live match-performance rating: the SAME `live_rating` the
// engine already computes - built ENTIRELY from what this player has
// actually done in the match so far (tries, carries, tackles, turnovers,
// ... - see `MatchEngine.match_rating_for`/`PlayerMatchStats.rating10`),
// NEVER from their underlying ability/fit (user: "yeteneğinin hiçbir önemi
// olmaması lazım, tamamen maçta yapabildiği şeylere bağlı") - just re-scaled
// from its native 1-100 wire value to the familiar 1-10/one-decimal shown
// here, not a new, separately invented number. `natural_fit`/`condition`
// stay 1-100 everywhere, unchanged - only this one derived in-match
// performance score gets the 1-10 treatment and Sofascore-style coloring.
function matchRating10(liveRating) {
  return Math.max(0, Math.min(10, liveRating / 10));
}
function sofascoreRatingColor(r) {
  if (r >= 9.0) return "#1a5fb4"; // 9-10: dark blue - an exceptional performance
  if (r >= 8.0) return "#5bb8f5"; // 8-9: light blue - a very good performance
  if (r >= 7.0) return "#8bc34a";
  if (r >= 6.0) return "#e0a030";
  return "#e0503a";
}
function ratingBadgeHtml(liveRating) {
  if (liveRating === undefined || liveRating === null) return `<div class="live-pitch-marker-rating" style="background:${"var(--border)"}">-</div>`;
  const r = matchRating10(liveRating);
  return `<div class="live-pitch-marker-rating" style="background:${sofascoreRatingColor(r)}">${r.toFixed(1)}</div>`;
}

// FIFA-style "player form" arrow - the per-match form level the engine
// rolls once per player at kickoff (`PLAYER_FORM_LEVELS = (-2,-1,0,1,2)`,
// a bell curve, see `MatchEngine.form_level_for`/`_form_adjusted`) is
// already folded into every rating this engine computes - this just shows
// that SAME rolled number directly as an up/down arrow, instead of leaving
// it invisible inside the live rating. 0 shows no arrow at all (an
// ordinary day isn't a notable trend either way).
function formArrowHtml(formLevel) {
  if (formLevel === undefined || formLevel === null || formLevel === 0) return "";
  const up = formLevel > 0;
  const double = Math.abs(formLevel) >= 2;
  const cls = up ? "form-up" : "form-down";
  const arrow = up ? "▲" : "▼";
  return `<div class="live-pitch-marker-form ${cls}">${double ? arrow + arrow : arrow}</div>`;
}

// Momentum smiley - like form, a player's STARTING momentum is now also
// rolled once at kickoff (same 5-tier bell curve, a separate RNG draw so it
// can land on a different sign than form for the same player - a player may
// carry personal momentum/mood into the match independent of anything that
// happens in it). Unlike form, momentum then keeps moving in-match via real
// events and decays back toward 0 on a clock (see `MOMENTUM_*` in
// match_engine.py / `SpatialMatchState.momentum_level_for`). Same 5-tier
// scale and "0 shows nothing MID-MATCH" convention as `formArrowHtml`,
// reusing the exact same badge mechanism (a sibling child div inside the
// marker/chip), not a new rendering system.
// Pre-match, the rolled value is usually non-zero already (same as form) -
// `showNeutral=true` just ensures a level-0 roll still shows the neutral
// face instead of being hidden, mirroring form's pre-match visibility;
// mid-match keeps the original "0 = hidden" behavior.
const MOMENTUM_FACES = {"-2": "\u{1F623}", "-1": "\u{1F641}", "0": "\u{1F610}", "1": "\u{1F642}", "2": "\u{1F604}"};
function momentumSmileyHtml(momentumLevel, showNeutral) {
  const level = momentumLevel ?? 0;
  if (!showNeutral && level === 0) return "";
  const face = MOMENTUM_FACES[String(level)];
  if (!face) return "";
  const cls = level > 0 ? "momentum-up" : level < 0 ? "momentum-down" : "momentum-neutral";
  return `<div class="live-pitch-marker-momentum ${cls}">${face}</div>`;
}

function liveTeamPitchHtml(side, state, subsAllowed, idPrefix, competitionKey) {
  const {lineup, bench} = previewLineupFor(state, side);
  const pending = pendingActionsFor(state, side);
  const serverIdByPosition = new Map(state[side].lineup.map(p => [p.position, p.id]));
  const cardByName = new Map((state.active_card_players?.[side] || []).map(c => [c.player, c]));
  // Before kickoff (no events played yet), `live_rating` would show a
  // FIFA-style "performance" badge despite nothing having happened yet
  // (user-reported confusion: "maçtan önce yüksek vermiş bayağı") - stays
  // hidden until the match actually kicks off. `form_level`, by contrast,
  // is a real, already-decided fact at this point (today's per-match form
  // is rolled once at `start()`, before the pre-match screen is even
  // shown) - the user explicitly wants to see it pre-match too ("maçtan
  // önce oyuncunun o an maçtaki formunun ne olacağını da görebilelim"), so
  // it's shown regardless of kickoff, same subsAllowed-only gate as always.
  const hasKickedOff = !isPreKickoffState(state);
  // Real jersey color/pattern (new) - the SAME data/resolution the Spatial
  // Engine's own pitch dots already use (`resolveTeamColors`,
  // `club_kit_patterns.py`/`team_kit_patterns.py`), just rendered as a CSS
  // background swatch instead of an SVG `<pattern>` fill since these are
  // plain HTML cards (see `jerseySwatchHtml`/`jerseyCssBackground`) - this
  // screen previously showed no jersey color/pattern at all.
  const teamColors = resolveTeamColors(state.home.name, state.away.name);
  const jerseySwatch = jerseySwatchHtml(side, teamColors);
  const markers = lineup.map(p => {
    const pos = TEAM_SHEET_FORMATION[p.position] || {x: 50, y: 50};
    const left = (pos.x / 150 * 100).toFixed(2);
    const top = (pos.y / 100 * 100).toFixed(2);
    const cond = p.condition === undefined ? "-" : p.condition.toFixed(0);
    // "Pending" (new) - this position's occupant differs from the server's
    // last-confirmed lineup, i.e. it's part of an unsaved change (either
    // end of a swap, or a fresh substitute) - a visible cue of exactly
    // what "Save team" would actually change, not just a text count above.
    const isPending = serverIdByPosition.get(p.position) !== p.id;
    const card = cardByName.get(p.name);
    const cardClass = card ? ` carded-${card.card_type}` : "";
    const cardBadge = card
      ? `<div class="live-pitch-marker-card">${card.card_type === "red" ? "RED" : `YC back ${card.remaining}'`}</div>`
      : "";
    // AI-controlled opponents (!subsAllowed): the user explicitly doesn't
    // want to see the opposition's fit/energy numbers - only this match's
    // own live performance rating is shown for them, same as a real
    // broadcast only ever shows a rival's in-match rating, never their
    // training-ground fitness data.
    const statLine = subsAllowed
      ? `<div class="live-pitch-marker-stat muted">fit ${p.natural_fit.toFixed(1)} &middot; cond ${cond}</div>`
      : "";
    return `<div class="live-pitch-marker${isPending ? " pending" : ""}${cardClass}${conditionWarningClass(subsAllowed ? p.condition : undefined)}"
        style="left:${left}%; top:${top}%" draggable="${!!subsAllowed}"
        data-side="${side}" data-kind="onfield" data-position="${p.position}" data-id="${p.id}">
      ${hasKickedOff ? ratingBadgeHtml(p.live_rating) : ""}
      ${subsAllowed ? formArrowHtml(p.form_level) : ""}
      ${subsAllowed ? momentumSmileyHtml(p.momentum_level, !hasKickedOff) : ""}
      ${jerseySwatch}
      ${cardBadge}
      <div class="live-pitch-marker-pos">${p.position}</div>
      <div class="live-pitch-marker-name">${p.name}</div>
      ${statLine}
    </div>`;
  }).join("");
  const benchChips = bench.map(p => `
    <div class="live-bench-chip" draggable="${!!subsAllowed}" data-side="${side}" data-kind="bench" data-id="${p.id}">
      ${jerseySwatch}${subsAllowed ? formArrowHtml(p.form_level) : ""}${subsAllowed ? momentumSmileyHtml(p.momentum_level, !hasKickedOff) : ""}${p.name}${subsAllowed ? ` <span class="muted">(${p.natural_position}, fit ${p.natural_fit.toFixed(1)}, condition ${p.condition.toFixed(0)})</span>` : ` <span class="muted">(${p.natural_position})</span>`}
    </div>`).join("") || `<span class="muted">(no bench players left)</span>`;
  const pendingLine = pending.length
    ? `<p class="muted">${pending.length} unsaved change${pending.length > 1 ? "s" : ""} -
        <button class="live-save-team-btn" data-side="${side}">Save team</button>
        <button class="live-undo-team-btn" data-side="${side}">Undo last change</button>
        <button class="live-discard-team-btn" data-side="${side}">Discard changes</button></p>`
    : "";
  return `
    <div class="live-team-pitch" data-side="${side}">
      <svg class="pitch-svg" viewBox="0 0 150 100">${pitchFrameSvg(competitionKey)}</svg>
      <div class="live-pitch-overlay" id="${idPrefix}-overlay">${markers}</div>
    </div>
    ${subsAllowed ? `<p class="muted">Drag a bench player onto a position to substitute, or drag one on-field player onto another to swap positions.</p>` : ""}
    <div class="live-bench-chips">${benchChips}</div>
    ${pendingLine}`;
}

// The old per-row table (Position/Player/Fit/Condition/Live rating +
// Substitute.../Swap positions... buttons) is gone - once the pitch view
// above (`liveTeamPitchHtml`) shows the same 15 players with the same
// drag-and-drop substitute/swap actions AND the bench already lists
// position+fit+condition in its chips, the table underneath was just the
// same information twice (user: "altta hala eski şey gözüküyor, bunun
// sanki olmaması lazım"). Only the real, still-useful "X/8 used" count -
// which the pitch view doesn't show - survives here.
function liveLineupTable(side, lineup, bench, allowSubs, subsUsed, maxSubs) {
  return allowSubs
    ? `<p class="muted">Substitutions used: ${subsUsed} / ${maxSubs}${subsUsed >= maxSubs ? " - cap reached, no more substitutions allowed" : ""}</p>`
    : "";
}

// A TV-broadcast-style scoreboard (crest + short code either side of the
// score, active yellow/red card indicators, tries-so-far, half/clock, each
// team's real jersey color along the bottom) for the LIVE (in-progress, not
// yet finished) match screen - the user's own reference point was a real
// broadcast graphic, not any one specific channel's exact design (there's
// no single global rugby broadcaster - checked live), so this is one
// consistent style reused for every tournament/mode rather than trying to
// replicate a particular network's look.
// Resolves a `COMPETITION_LOGOS` crest for the scoreboard's own center logo
// - the specific tournament's own crest when one is known
// (`competitionLogoCodeForKey`, same lookup the Tournament-mode card grid
// already uses), falling back to World Rugby's own logo for anything with
// no specific tournament context (a plain friendly, Draft/Draft Cup, an
// untagged Season-mode fixture, ...) - the center is never left empty.
function competitionCenterLogoSrc(competitionKey) {
  // `competitionLogoCodeForKey` covers the national-tournament card keys
  // (six_nations, nations_championship, ...) via an explicit map; club
  // league keys (premiership, top14, urc, ...) have no entry in that map
  // because the key itself already IS a valid `COMPETITION_LOGOS` code
  // (see `CLUB_COMPETITION_CODES` in competition_logos.py) - so fall back
  // to using the raw key as the code before giving up to the World Rugby
  // logo.
  const code = competitionKey && (competitionLogoCodeForKey(competitionKey) || competitionKey);
  return (code && COMPETITION_LOGOS[code]) || COMPETITION_LOGOS.world_rugby || null;
}

// `cfg`: {homeName, awayName, homeCode, awayCode, scoreHome, scoreAway,
// minute, homeTries, awayTries, activeCardsHome, activeCardsAway,
// competitionLogoSrc} - plain values, not the raw live-state object, so the
// SAME function renders both the just-paused snapshot AND (via
// `broadcastScoreboardCfgAtCursor` below) any earlier point the paced
// reveal is currently animating through - otherwise the score/clock/tries
// at the top jumped straight to their final/paused values while the
// commentary feed below was still catching up to that same moment (user-
// reported: "sonraki karar verme mekanizmasına direkt ışınlanıyor" - the
// top looked teleported ahead of the reveal).
// `idPrefix` must be unique per on-screen instance (same box can get
// rebuilt repeatedly as the match progresses).
function broadcastScoreboardHtml(cfg, idPrefix) {
  const homeColor = teamColorFor(cfg.homeName, "#3c8df5");
  const awayColor = teamColorFor(cfg.awayName, "#f5d33c");
  const firstHalf = cfg.minute <= 40;
  // `cards`: [{type: "yellow"|"red", remaining}] - `remaining` (real
  // match-minutes until the player's back on, counting down from 10) is
  // only meaningful for a yellow; a red has no return, so no countdown is
  // shown for it.
  const cardBarHtml = (cards) => (cards || []).map(c => `
    <span class="bsb-card-row">
      <span class="bsb-card bsb-card-${c.type}"></span>
      ${c.type === "yellow" ? `<span class="bsb-card-time">${c.remaining}'</span>` : ""}
    </span>`).join("");
  // The competition/World Rugby crest sits BEHIND the score numbers (not
  // beside them) - the score itself stretches to the row's edges
  // (`justify-content: space-between`, see CSS) to make room for it,
  // rather than the numbers and the crest competing for the same center
  // column (the user's own request: "numaraları köşelere kaydırıp ortaya
  // turnuva logosunu sığdıralım").
  const centerLogoHtml = cfg.competitionLogoSrc
    ? `<img src="${cfg.competitionLogoSrc}" alt="" class="bsb-center-logo">` : "";
  return `
    <div class="broadcast-scoreboard" id="${idPrefix}">
      <div class="bsb-row">
        <div class="bsb-side">
          <div class="bsb-cards">${cardBarHtml(cfg.activeCardsHome)}</div>
          ${logoImgHtml(cfg.homeName, 26)}
          <span class="bsb-code">${cfg.homeCode}</span>
        </div>
        <div class="bsb-center">
          <div class="bsb-score">
            <span>${cfg.scoreHome}</span>
            ${centerLogoHtml}
            <span>${cfg.scoreAway}</span>
          </div>
          <div class="bsb-periods"><span class="${firstHalf ? "active" : ""}">1H</span><span class="${firstHalf ? "" : "active"}">2H</span></div>
        </div>
        <div class="bsb-side">
          <span class="bsb-code">${cfg.awayCode}</span>
          ${logoImgHtml(cfg.awayName, 26)}
          <div class="bsb-cards">${cardBarHtml(cfg.activeCardsAway)}</div>
        </div>
      </div>
      <div class="bsb-tries-row">
        <span class="bsb-tries">${cfg.homeTries}T</span>
        <span class="bsb-clock">${cfg.minute}'</span>
        <span class="bsb-tries">${cfg.awayTries}T</span>
      </div>
      <div class="bsb-strip">
        <div class="bsb-strip-half" style="background:${homeColor}"></div>
        <div class="bsb-strip-half" style="background:${awayColor}"></div>
      </div>
    </div>`;
}

// Same config shape, but computed as of the paced reveal's current cursor
// (`events.slice(0, cursor)`) rather than the final/paused state - so the
// scoreboard's minute/score/tries/cards animate in step with the
// commentary feed instead of jumping straight to the end.
function broadcastScoreboardCfgAtCursor(events, cursor, homeName, awayName, homeCode, awayCode, competitionKey) {
  const shown = events.slice(0, Math.min(cursor, events.length));
  const score = scoreAtCursor(events, cursor);
  const minute = shown.length ? shown[shown.length - 1].minute : 0;
  const triesFor = (name) => shown.filter(e => e.team === name && e.text.includes("TRY!")).length;
  // Mirrors the backend's `_active_card_types` (webapp_json.py) exactly - a
  // red stays active for the rest of the match, a yellow for 10 real
  // match-minutes from when it was shown - but derived from the events
  // actually revealed so far (text always contains "yellow card"/"red
  // card", same convention `_issue_card` always writes), not the final state.
  const activeCardsFor = (name) => {
    const cards = [];
    for (const e of shown) {
      if (e.team !== name) continue;
      if (/red card/i.test(e.text)) cards.push({type: "red"});
      else if (/yellow card/i.test(e.text)) {
        const remaining = 10 - (minute - e.minute);
        if (remaining > 0) cards.push({type: "yellow", remaining});
      }
    }
    return cards;
  };
  return {
    homeName, awayName, homeCode, awayCode,
    scoreHome: score.home, scoreAway: score.away, minute,
    homeTries: triesFor(homeName), awayTries: triesFor(awayName),
    activeCardsHome: activeCardsFor(homeName), activeCardsAway: activeCardsFor(awayName),
    competitionLogoSrc: competitionCenterLogoSrc(competitionKey),
  };
}

// `renderLiveMatchState`/`renderReport` re-render the same box (same
// `playbackId`/`targetId`) repeatedly as a live match progresses (every
// "Resume play"/"Skip to next substitution point" click rebuilds the whole
// box from scratch, including a brand-new `pacedEventReveal`). Without
// this, the PREVIOUS render's `setInterval` timer kept running in the
// background against its own stale `cursor`/`events` closure even after
// its DOM elements were wiped out by `box.innerHTML = ...` - harmless to
// look at (nothing visible to paint into), but it kept firing
// `playCheerSound()` for events the user had already moved past, which is
// exactly the "cheer plays again after I've already clicked past those
// scores" bug. Every `pacedEventReveal(...)` call site must go through
// this wrapper, keyed by the same stable id the caller already uses for
// its container (`playbackId`/`targetId`), so the old timer is always
// stopped before the new one starts.
const activePacedReveals = {};
function startPacedReveal(key, ...args) {
  if (activePacedReveals[key]) activePacedReveals[key].stop();
  const reveal = pacedEventReveal(...args);
  activePacedReveals[key] = reveal;
  return reveal;
}

// `liveRevealProgress`: boxId -> {sessionId, shown} - how many of this
// session's events were already fully shown as of the LAST render, so a
// fresh render (after a continue/substitute) only paces the reveal of
// events that arrived since then, instead of re-revealing the whole list
// from scratch every time (the live state response always contains every
// event up to the current pause point, not just new ones).
const liveRevealProgress = {};

// Live match stats table: a smaller subset of `renderReport`'s own box
// score, built from the SAME `_team_stats_json` shape the backend now
// also includes on the in-progress `_live_match_state_json` response
// (previously only computed at full time) - so a manager can read real
// running totals (possession/territory/carries/tackles/set-piece/kicking)
// while a live match is paused, not just after the final whistle.
// Monte Carlo "what-if" comparison: the SAME two lineups run many times
// (`/api/match/monte_carlo`, `rugby_sim/tournament/monte_carlo.py`),
// rendered here as real percentage-bar distributions - never collapsed
// into one single mean/median number. Every bar's width/pct comes
// straight from the server's own real tally of simulated outcomes.
function mcBarRowsHtml(entries, labelFn) {
  return entries.map(e => `
    <div class="mc-bar-row">
      <span class="mc-bar-label" title="${labelFn ? labelFn(e) : e.label}">${labelFn ? labelFn(e) : e.label}</span>
      <div class="mc-bar-track"><div class="mc-bar-fill" style="width:${e.pct}%"></div></div>
      <span class="mc-bar-pct">${e.pct}%</span>
    </div>`).join("");
}

function mcStatLabel(name) {
  return name.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

function monteCarloReportHtml(data, homeName, awayName) {
  const outcomeEntries = [
    {label: `${homeName} wins`, pct: data.outcome_pct.home_win},
    {label: "Draw", pct: data.outcome_pct.draw},
    {label: `${awayName} wins`, pct: data.outcome_pct.away_win},
  ];
  const pomEntries = (data.player_of_the_match_distribution || []).slice(0, 10)
    .map(e => ({label: `${e.name} (${e.team})`, pct: e.pct}));

  const scoreCols = [homeName, awayName].map(name => `
    <div>
      <h5>${name} score</h5>
      ${mcBarRowsHtml((data.score_distribution[name] || []).map(e => ({label: `${e.label} points`, pct: e.pct})))}
    </div>`).join("");

  const statNames = Object.keys(data.team_stats_distribution[homeName] || {});
  const statBlocks = statNames.map(statName => `
    <div class="mc-stat-block">
      <h5>${mcStatLabel(statName)}</h5>
      <div class="mc-two-col">
        <div>
          <div class="muted">${homeName}</div>
          ${mcBarRowsHtml(data.team_stats_distribution[homeName][statName] || [])}
        </div>
        <div>
          <div class="muted">${awayName}</div>
          ${mcBarRowsHtml(data.team_stats_distribution[awayName][statName] || [])}
        </div>
      </div>
    </div>`).join("");

  return `
    <h3>Monte Carlo result (${data.runs} matches simulated)</h3>
    <div class="mc-stat-block">
      <h5>Match outcome distribution</h5>
      ${mcBarRowsHtml(outcomeEntries)}
    </div>
    <div class="mc-two-col">${scoreCols}</div>
    <div class="mc-stat-block">
      <h5>Player of the Match distribution</h5>
      ${mcBarRowsHtml(pomEntries)}
    </div>
    ${collapsibleHtml("mc-all-stats", "Full percentage distribution for every stat", statBlocks, false)}
  `;
}

function liveStatsTableHtml(stats, skipHeading) {
  const entries = Object.entries(stats || {});
  if (!entries.length) return "";
  const pct = v => (v === null || v === undefined) ? "-" : `${v}%`;
  const rows = entries.map(([name, s]) => `
    <tr><td>${name}</td><td>${s.tries}</td><td>${s.penalty_goals}</td><td>${s.drop_goals}</td>
    <td>${s.possession_pct ?? "-"}%</td><td>${s.territory_pct}%</td>
    <td>${s.carries ?? 0}</td><td>${s.metres_gained ?? 0}</td>
    <td>${s.tackles_made ?? 0}/${s.tackles_missed ?? 0}</td>
    <td>${s.turnovers_won ?? 0}/${s.turnovers_conceded ?? 0}</td>
    <td>${s.scrums_won ?? 0}/${s.scrums_contested ?? 0} (${pct(s.scrum_success_rate)})</td>
    <td>${s.lineouts_won ?? 0}/${s.lineouts_contested ?? 0} (${pct(s.lineout_success_rate)})</td>
    <td>${s.kicking_accuracy !== null && s.kicking_accuracy !== undefined ? pct(s.kicking_accuracy) : "-"}</td>
    <td>${s.yellow_cards}/${s.red_cards}</td></tr>`).join("");
  return `
    ${skipHeading ? "" : "<h4>Live stats</h4>"}
    <table class="stats">
      <tr><th>Team</th><th>Tries</th><th>Pens</th><th>DGs</th>
      <th>Poss</th><th>Territory</th><th>Carries</th><th>Metres</th>
      <th>Tackles m/mi</th><th>Turnovers w/c</th>
      <th>Scrums</th><th>Lineouts</th><th>Kick acc</th><th>Cards Y/R</th></tr>
      ${rows}
    </table>`;
}

// Manager-controls pass: a `pending_penalty` on the live state means a
// decision-team's own penalty is awaiting a real choice instead of the AI
// auto-picking - "Resume play"/skip is hidden (it's a no-op server-side
// anyway while a decision is pending) and this panel takes its place.
// "Kick for posts" is only offered when `can_go_for_posts` is true (own-22/
// own-tryline penalties stay realism-gated, see `_apply_penalty_decision`
// server-side) - never shown as a button the manager could pick and have
// silently rejected.
function penaltyDecisionHtml(pending) {
  if (!pending) return "";
  return `
    <div class="row" id="penalty-decision" style="border:1px solid var(--accent); border-radius:8px; padding:10px 14px; gap:10px;">
      <strong>${pending.team} won a penalty - what should they do?</strong>
      ${pending.can_go_for_posts ? `<button class="pen-decide-btn" data-choice="posts">Kick for posts</button>` : ""}
      <button class="pen-decide-btn" data-choice="touch">Kick to touch</button>
      <button class="pen-decide-btn" data-choice="quick_tap">Quick tap</button>
      <button class="pen-decide-btn" data-choice="scrum">Take the scrum</button>
      <button class="pen-decide-btn muted" data-choice="auto">Let the AI decide</button>
      <span class="muted" id="penalty-decision-status"></span>
    </div>`;
}

// A genuine pre-kickoff screen: the server-side engine is already
// registered (see `_start_live_match(auto_advance_to_first_checkpoint=False)`)
// but sitting at minute 0 with zero events - nothing has been simulated
// yet, so a tactics choice made here genuinely applies from the very
// first minute, not from whatever checkpoint the match happened to
// already be at. Shown exactly once per match, in EVERY mode (Friendly,
// Draft, Tournament/Season's own per-fixture pause, Classic Matches) -
// `renderLiveMatchState` itself only ever sees a state whose events
// already exist, so this is a separate, earlier screen, not a variant of
// it. "Start match" hands off to the normal paced live-match UI; "Simulate
// match" runs the exact same auto-continue/auto-decide-penalty loop the
// in-match "Skip to end of match" button already uses, just before the
// live view is ever shown, going straight to the final report.
function isPreKickoffState(state) {
  return !state.finished && state.minute === 0 && (!state.events || state.events.length === 0);
}

function renderPreMatchScreen(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler) {
  const boxKey = boxId || "live-match-area";
  const box = document.getElementById(boxKey);
  const showHome = allowSubsFor === undefined || allowSubsFor === null || allowSubsFor === "home";
  const showAway = allowSubsFor === undefined || allowSubsFor === null || allowSubsFor === "away";
  const rerenderThis = () => renderPreMatchScreen(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
  // Pre-match team management (new) - the SAME pitch/drag-and-drop/bench
  // view the live mid-match screen uses (`liveTeamPitchHtml`), reused as-is
  // here since the pre-kickoff `state` already has the exact same
  // home/away lineup+bench shape. Any edit made here still goes through
  // "Save team" against the real `/substitute`/`/swap` endpoints, but
  // tagged as NOT a real substitution (see `count_as_substitution` in
  // `saveLivePendingTeam`) - kickoff team selection, not one of the real 8
  // in-match replacements.
  const oneSidePreMatchHtml = (side, name, lineup) => `
    <h4 style="margin:0 0 6px">${logoImgHtml(name, 32)}${name}</h4>
    ${collapsibleHtml(`prematch-${side}-tac-group`, "Tactics (attack/defense/kicking)", `
      ${tacticsPickerHtml(`prematch-${side}`, name)}
      ${favoredPlayerPickerHtml(`prematch-${side}`, lineup)}`, false)}
    ${liveTeamPitchHtml(side, state, true, `prematch-${side}`, competitionKey)}`;
  // Same collapse as the live/finished screens below - once this real
  // pre-kickoff screen exists, the squad-builder/Monte-Carlo setup panel
  // above it (`#friendly-setup`/`#draft-setup`/etc.) is done being useful
  // and only pushes this screen down the page (user-reported: picking both
  // teams left the pre-match pitch screen buried under a fully-expanded
  // squad builder). No-op for any `reportTargetId` with no matching entry
  // in `REPORT_SETUP_IDS`.
  const setupCollapseHtml = collapseReportSetup(reportTargetId);
  box.innerHTML = `
    ${setupCollapseHtml}
    <h3 style="margin:0 0 6px">${state.home.name} v ${state.away.name}</h3>
    <p class="muted" style="margin:0 0 8px">Set tactics and, if you want, edit your starting lineup for the side(s) you
      control (drag a bench player onto a position, or swap two on-field players), then kick off -
      or simulate the whole match instantly without watching it live.</p>
    <div class="row" style="align-items:flex-start; flex-wrap:wrap; gap:14px;">
      ${showHome ? `<div style="flex:1; min-width:280px;">${oneSidePreMatchHtml("home", state.home.name, state.home.lineup)}</div>` : ""}
      ${showAway ? `<div style="flex:1; min-width:280px;">${oneSidePreMatchHtml("away", state.away.name, state.away.lineup)}</div>` : ""}
    </div>
    <div class="row">
      <button id="prematch-start">Start match</button>
      <button id="prematch-simulate">Simulate match</button>
      ${monteCarloHandler ? `<button id="prematch-montecarlo">Monte Carlo match</button>` : ""}
      <span class="muted" id="prematch-status"></span>
    </div>
    ${monteCarloHandler ? `<div id="prematch-mc-panel" class="hidden" style="margin-top:14px; border-top:1px solid var(--border); padding-top:14px;"></div>` : ""}`;
  wireCollapsibles(box);
  wireLiveTeamPitchDnD(box, state, rerenderThis);
  if (monteCarloHandler) {
    const mcBtn = document.getElementById("prematch-montecarlo");
    const mcPanel = document.getElementById("prematch-mc-panel");
    mcBtn.onclick = () => {
      mcPanel.classList.toggle("hidden");
      if (!mcPanel.classList.contains("hidden") && !mcPanel.dataset.wired) {
        monteCarloHandler(mcPanel);
        mcPanel.dataset.wired = "1";
      }
    };
  }
  box.querySelectorAll(".live-save-team-btn").forEach(btn => {
    btn.onclick = () => saveLivePendingTeam(state, btn.dataset.side, boxId, onFinished, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
  });
  box.querySelectorAll(".live-discard-team-btn").forEach(btn => {
    btn.onclick = () => { clearPendingActions(state, btn.dataset.side); rerenderThis(); };
  });
  box.querySelectorAll(".live-undo-team-btn").forEach(btn => {
    btn.onclick = () => { pendingActionsFor(state, btn.dataset.side).pop(); rerenderThis(); };
  });
  const blockIfPendingChanges = (status) => {
    if (!hasAnyPendingActions(state)) return false;
    showError(status, "You have unsaved lineup changes - Save team or Discard changes first.");
    return true;
  };

  async function applyPreMatchTactics() {
    if (showHome) {
      const t = readTactics("prematch-home");
      const favoredPlayer = readFavoredPlayer("prematch-home");
      if (Object.keys(t).length || favoredPlayer) {
        await api(`/api/match/live/${state.session_id}/set_tactics`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({team: state.home.name, tactics: t, favored_player: favoredPlayer}),
        });
      }
    }
    if (showAway) {
      const t = readTactics("prematch-away");
      const favoredPlayer = readFavoredPlayer("prematch-away");
      if (Object.keys(t).length || favoredPlayer) {
        await api(`/api/match/live/${state.session_id}/set_tactics`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({team: state.away.name, tactics: t, favored_player: favoredPlayer}),
        });
      }
    }
  }

  document.getElementById("prematch-start").onclick = async () => {
    const status = document.getElementById("prematch-status");
    if (blockIfPendingChanges(status)) return;
    setStatus(status, "kicking off...");
    try {
      await applyPreMatchTactics();
      const next = await api(`/api/match/live/${state.session_id}/continue`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
      });
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  document.getElementById("prematch-simulate").onclick = async () => {
    const status = document.getElementById("prematch-status");
    if (blockIfPendingChanges(status)) return;
    setStatus(status, "simulating the whole match...");
    try {
      await applyPreMatchTactics();
      let current = state;
      let guard = 0;
      while (!current.finished && guard < 2000) {
        guard += 1;
        if (current.pending_penalty) {
          current = await api(`/api/match/live/${current.session_id}/decide_penalty`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({choice: "auto"}),
          });
        } else {
          current = await api(`/api/match/live/${current.session_id}/continue`, {
            method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
          });
        }
      }
      if (!current.finished) {
        throw new Error("the match didn't reach full time within a reasonable number of steps - this is a real bug, not expected.");
      }
      renderLiveMatchState(current, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

function renderLiveMatchState(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler) {
  if (isPreKickoffState(state)) {
    renderPreMatchScreen(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
    return;
  }
  const boxKey = boxId || "live-match-area";
  const box = document.getElementById(boxKey);

  // Once the match is actually over, don't render any of the mid-match live
  // UI at all - no lineup/"Substitute..." tables (there's nothing left to
  // substitute for), no partial "paused at X'" event log, no Resume/skip
  // buttons. Rendering those alongside the final report used to show the
  // match twice: the live view's own last chunk of events in one box, and
  // the full final report's complete event list in another, right below
  // it. Now this box is cleared and the one full report is the only thing
  // shown, in every mode (friendly, tournament, draft) that uses this
  // function - they all funnel through here.
  if (state.finished) {
    box.innerHTML = "";
    if (state.result) {
      renderReport(state.result, reportTargetId, true);
    }
    if (onFinished) onFinished(state);
    return;
  }

  // Same reasoning as `renderReport`'s own setup-collapse below: once a
  // match is actually live (not just being set up), the team-build panels
  // above it are done being useful and only push the live view down the
  // page - user-reported: the live match box didn't even fit on screen
  // without scrolling PAST a fully-expanded squad builder first. Reuses the
  // exact same collapse+"Change teams" button mechanism `renderReport`
  // already has for the FINISHED report (`collapseReportSetup`) - a no-op
  // for any `reportTargetId` with no matching entry in `REPORT_SETUP_IDS`
  // (e.g. Tournament/Season, which already collapse their own setup a
  // different way via `setSetupSectionsVisible`).
  const setupCollapseHtml = collapseReportSetup(reportTargetId);

  const homeSubsAllowed = allowSubsFor === undefined || allowSubsFor === null || allowSubsFor === "home";
  const awaySubsAllowed = allowSubsFor === undefined || allowSubsFor === null || allowSubsFor === "away";

  if (!liveRevealProgress[boxKey] || liveRevealProgress[boxKey].sessionId !== state.session_id) {
    liveRevealProgress[boxKey] = {sessionId: state.session_id, shown: 0};
  }
  pendingSwap = null;
  const startAt = Math.min(liveRevealProgress[boxKey].shown, state.events.length);
  const playbackId = `${boxKey}-live-playback`;

  // Manager-controls pass, follow-up: tactics are no longer picked once
  // at tournament/season start and locked in - the live match screen
  // itself (the real "before this match"/"mid-match" moment) is where a
  // manager can set or change their own team's gameplan, via
  // `MatchEngine.update_tactics` applying live. Only shown for a side the
  // caller actually lets this user control (same `homeSubsAllowed`/
  // `awaySubsAllowed` gate substitutions already use).
  // Team management (tactics + substitutions): previously both teams side
  // by side in a 2-column grid - at realistic widths, a 6-column lineup
  // table (Position/Player/Fit/Condition/Live rating/Substitute.../Swap
  // positions...) squeezed into half the screen overflowed and the
  // "Substitute.../Swap positions..." buttons wrapped over the stats,
  // exactly the user's own screenshot ("taşmış, oyuncu seçimi
  // yapamıyoruz"). Now one side at a time, full width, via its own small
  // Home/Away tab (same `tabGroupHtml`/`wireTabGroups` machinery the outer
  // Live stats/Team management/Monte Carlo tabs already use, nested here
  // with its own unique group id - `wireTabGroups(box)` already scans the
  // WHOLE box for any `[data-tabgroup]`, so this needs no extra wiring).
  const oneSideTeamMgmtHtml = (side, name, subsAllowed, lineup, bench, subsUsed, maxSubs) => `
    <h4>${logoImgHtml(name, 32)}${name}</h4>
    ${subsAllowed ? collapsibleHtml(`${playbackId}-tac-${side}-group`, "Tactics (attack/defense/kicking)", `
      ${tacticsPickerHtml(`${playbackId}-tac-${side}`, name)}
      ${favoredPlayerPickerHtml(`${playbackId}-tac-${side}`, lineup)}
      <div class="row">
        <button class="live-apply-tactics-btn" data-side="${side}">Apply tactics</button>
        <span class="muted" id="${playbackId}-tac-${side}-status"></span>
      </div>`, false) : aiControlledPanelHtml(name)}
    ${liveTeamPitchHtml(side, state, subsAllowed, `${playbackId}-${side}`, competitionKey)}
    ${liveLineupTable(side, lineup, bench, subsAllowed, subsUsed, maxSubs)}`;
  const teamManagementHtml = `
    ${tabGroupHtml(`${playbackId}-team-mgmt`, [
      {
        id: "home", label: `${state.home.name} (Home)`,
        bodyHtml: oneSideTeamMgmtHtml("home", state.home.name, homeSubsAllowed, state.home.lineup, state.home.bench, state.home.subs_used, state.max_substitutions),
      },
      {
        id: "away", label: `${state.away.name} (Away)`,
        bodyHtml: oneSideTeamMgmtHtml("away", state.away.name, awaySubsAllowed, state.away.lineup, state.away.bench, state.away.subs_used, state.max_substitutions),
      },
    ])}`;

  // FM style: the 3 clickable tabs (Live stats / Team management / Monte
  // Carlo preview) sit right under the playback controls, BEFORE the
  // pitch+event-log row - previously they were the very last thing in the
  // box, after the (potentially long, scrolling) event log, so reaching
  // them meant scrolling past the whole match first (user-reported: "altta
  // kalıyor ve insanın pek kullanası gelmiyor"). Only Monte Carlo
  // preview's own expanded body is allowed to run long/scroll on its own -
  // the tab ROW itself is always immediately reachable now.
  // A red card/injury to a side the user actually controls just hard-
  // stopped play early (see `stop_on_incident_for`/`stopped_for_incident`)
  // - a one-off banner naming exactly what happened, since there's no
  // persistent "injured player" to put a permanent icon on (the engine
  // already auto-subs an injury in immediately, same drive - only a red
  // card leaves the team actually short-handed).
  const incidentBanner = state.stopped_for_incident
    ? `<p class="live-incident-banner">⚠ ${(state.events[state.events.length - 1] || {}).text || "An incident just stopped play."}</p>`
    : "";
  // User-reported layout fix: the pitch+commentary view used to sit
  // UNCONDITIONALLY below the Live stats/Team management/Monte Carlo tabs,
  // regardless of which one was active - opening "Team management" meant
  // seeing its own full roster+pitch view ALSO stacked on top of this
  // second, always-visible pitch, nearly 5x the viewport's height with no
  // way to see just one or the other. Folding it into its own "Match" tab,
  // in the SAME exclusive tab group as the other three, means exactly one
  // of the four is ever visible at a time - the "cult management game"
  // single-focused-screen layout the user asked for, not everything
  // stacked at once.
  const matchViewHtml = `
    <div class="live-main-row">
      <div class="live-pitch-col">
        ${zoneBarHtml(`${playbackId}-zonebar`)}
        ${pitchSvgHtml(`${playbackId}-pitch`, competitionKey, resolveTeamColors(state.home.name, state.away.name))}
      </div>
      <div class="live-events-col">
        <div id="${playbackId}-events" class="events"></div>
      </div>
    </div>`;
  // This specific tab group should default to "Match" (not "nothing active"
  // - `tabGroupHtml`'s own generic default across every OTHER tab group in
  // the app) the very first time it's ever rendered, so the live match
  // opens straight onto the pitch instead of a blank tab area - but only
  // if the user (or a prior render) hasn't already picked a different tab,
  // which `activeTabByGroup` already remembers across re-renders.
  if (!(`${playbackId}-tabs` in activeTabByGroup)) activeTabByGroup[`${playbackId}-tabs`] = "match";
  box.innerHTML = `
    ${setupCollapseHtml}
    <h3>Live match - paused at ${state.minute}'</h3>
    ${incidentBanner}
    <div id="${playbackId}-sb-wrap">${broadcastScoreboardHtml(broadcastScoreboardCfgAtCursor(state.events, startAt, state.home.name, state.away.name, state.home.short_code, state.away.short_code, competitionKey), `${playbackId}-sb`)}</div>
    ${playbackControlsHtml(playbackId, false)}
    ${tabGroupHtml(`${playbackId}-tabs`, [
      {id: "match", label: "Match", bodyHtml: matchViewHtml},
      {id: "stats", label: "Live stats", bodyHtml: liveStatsTableHtml(state.stats, true)},
      {id: "teammgmt", label: "Team management", bodyHtml: teamManagementHtml},
      ...(allowMonteCarloPreview === false ? [] : [{
        id: "mc", label: "Monte Carlo preview",
        bodyHtml: `<div class="row">
          <button id="live-mc-preview">How might this match end? (can take a few seconds)</button>
          <span class="muted" id="live-mc-status"></span>
        </div>
        <div id="live-mc-report"></div>`,
      }]),
    ])}
    <div id="${playbackId}-penalty-slot"></div>
    <div class="row" ${state.pending_penalty ? 'style="display:none"' : ""}>
      <button id="live-continue">Resume play</button>
      <button id="live-auto-to-sub">Skip to next substitution point</button>
      <button id="live-skip-to-end">Skip to end of match</button>
      <span class="muted" id="live-status"></span>
    </div>`;

  const eventsEl = document.getElementById(`${playbackId}-events`);
  const sbWrapEl = document.getElementById(`${playbackId}-sb-wrap`);
  // The decision box only appears once the paced reveal has actually
  // caught up to the real moment that penalty was won (not immediately on
  // page load, ahead of the commentary text that explains it) - and the
  // whole slot goes back to empty the instant a choice is made (the
  // decide_penalty response has `pending_penalty: null`, so the very next
  // render's slot simply stays blank until the next one comes up).
  const showPendingPenalty = () => {
    const slot = document.getElementById(`${playbackId}-penalty-slot`);
    if (!slot || !state.pending_penalty) return;
    slot.innerHTML = penaltyDecisionHtml(state.pending_penalty);
    slot.querySelectorAll(".pen-decide-btn").forEach(btn => {
      btn.onclick = async () => {
        const status = document.getElementById("penalty-decision-status");
        setStatus(status, "applying...");
        try {
          const next = await api(`/api/match/live/${state.session_id}/decide_penalty`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({choice: btn.dataset.choice}),
          });
          renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      };
    });
  };
  const reveal = startPacedReveal(playbackId, eventsEl, state.events, startAt, undefined, showPendingPenalty, (h, a, cursor) => {
    if (!sbWrapEl) return;
    const cfg = broadcastScoreboardCfgAtCursor(
      state.events, cursor, state.home.name, state.away.name, state.home.short_code, state.away.short_code, competitionKey,
    );
    sbWrapEl.innerHTML = broadcastScoreboardHtml(cfg, `${playbackId}-sb`);
  }, state.home_advantage_for, {
    homeName: state.home.name, awayName: state.away.name,
    home: state.home.lineup, away: state.away.lineup,
  });
  wirePlaybackControls(playbackId, reveal);
  liveRevealProgress[boxKey].shown = state.events.length;
  wireTabGroups(box);
  wireCollapsibles(box);
  // User-reported: opening Team management mid-reveal didn't actually stop
  // the scoreboard/commentary from continuing to animate underneath it -
  // confusing when the whole point of switching there is to react to what
  // just happened. Now that the pitch+commentary view is its own "Match"
  // tab (not always visible underneath every other tab any more - see
  // above), the same reasoning extends to every other tab, not just Team
  // management: if you can't see the pitch, the reveal pauses, full stop -
  // switching back to "Match" (or closing a tab back to nothing) resumes
  // it. The outer tabs already toggle `.active` via `wireTabGroups` above;
  // `addEventListener` here runs AFTER `wireTabGroups`'s own `onclick` has
  // already updated `.active`, so checking it mid-handler is reliable.
  box.querySelectorAll(`.tab-btn[data-tabgroup="${playbackId}-tabs"]`).forEach(btn => {
    btn.addEventListener("click", () => {
      if (btn.dataset.tab !== "match" && btn.classList.contains("active")) {
        reveal.stop();
      } else if (!reveal.isDone()) {
        reveal.resume();
      }
    });
  });
  // Some non-"match" tab can already be the active one on THIS render (tab
  // choice is remembered across re-renders - see `activeTabByGroup` in
  // app_tournament.js - and the red-card/injury incident jump forces
  // "teammgmt" open too), not just reached by a click just now - pause
  // immediately in that case rather than waiting for the next click.
  if (activeTabByGroup[`${playbackId}-tabs`] !== "match") reveal.stop();

  box.querySelectorAll(".live-apply-tactics-btn").forEach(btn => {
    btn.onclick = async () => {
      const side = btn.dataset.side;
      const teamName = side === "home" ? state.home.name : state.away.name;
      const status = document.getElementById(`${playbackId}-tac-${side}-status`);
      setStatus(status, "applying...");
      try {
        const next = await api(`/api/match/live/${state.session_id}/set_tactics`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            team: teamName, tactics: readTactics(`${playbackId}-tac-${side}`),
            favored_player: readFavoredPlayer(`${playbackId}-tac-${side}`),
          }),
        });
        renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  });

  const rerenderThis = () => renderLiveMatchState(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
  wireLiveTeamPitchDnD(box, state, rerenderThis);
  box.querySelectorAll(".live-save-team-btn").forEach(btn => {
    btn.onclick = () => saveLivePendingTeam(state, btn.dataset.side, boxId, onFinished, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
  });
  box.querySelectorAll(".live-discard-team-btn").forEach(btn => {
    btn.onclick = () => { clearPendingActions(state, btn.dataset.side); rerenderThis(); };
  });
  box.querySelectorAll(".live-undo-team-btn").forEach(btn => {
    btn.onclick = () => {
      const queue = pendingActionsFor(state, btn.dataset.side);
      queue.pop();
      rerenderThis();
    };
  });
  const mcPreviewBtn = document.getElementById("live-mc-preview");
  if (mcPreviewBtn) {
    mcPreviewBtn.onclick = async () => {
      const status = document.getElementById("live-mc-status");
      setStatus(status, "simulating...");
      try {
        const data = await api(`/api/match/live/${state.session_id}/monte_carlo_preview`, {
          method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({n: 100}),
        });
        const mcBox = document.getElementById("live-mc-report");
        mcBox.innerHTML = monteCarloReportHtml(data, state.home.name, state.away.name);
        wireCollapsibles(mcBox);
        setStatus(status, "");
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  }

  // Per the user's explicit decision ("kaydetmeden devam edemezsin, önce
  // Save veya Discard yap"), any unsaved pending lineup change (from the
  // pitch drag-and-drop, see `liveTeamPitchHtml`) BLOCKS every one of
  // these three advance-the-match actions - it never silently discards
  // them for you.
  const blockIfPendingChanges = (status) => {
    if (!hasAnyPendingActions(state)) return false;
    showError(status, "You have unsaved lineup changes - Save team or Discard changes first.");
    return true;
  };
  // Which real team name(s) the human actually controls - sent as
  // `stop_on_incident_for` on every advance-the-match call, so the server
  // (see `MatchEngine.advance_to`'s new param) interrupts play the instant
  // ONE OF THESE sides' players gets a red card/injury, instead of playing
  // on to the next fixed checkpoint. An AI-controlled side's own red
  // cards/injuries never pause anything - same as a real manager, you only
  // react to YOUR OWN team's bad news mid-match.
  const humanControlledTeamNames = () => {
    const names = [];
    if (homeSubsAllowed) names.push(state.home.name);
    if (awaySubsAllowed) names.push(state.away.name);
    return names;
  };
  // If the server reports it stopped early for exactly this reason (not a
  // normal checkpoint, not a pending-penalty pause), jump the tab UI
  // straight to Team management - and to the affected side's own sub-tab -
  // on the very next render, instead of leaving the user looking at
  // whichever tab happened to be open (user: "direkt oyun dursun ve taktik
  // ekranına geçelim").
  const jumpToTeamManagementIfIncident = (next) => {
    if (!next.stopped_for_incident) return;
    const lastEvent = next.events[next.events.length - 1];
    const side = lastEvent ? (lastEvent.team === next.home.name ? "home" : lastEvent.team === next.away.name ? "away" : null) : null;
    activeTabByGroup[`${playbackId}-tabs`] = "teammgmt";
    if (side) activeTabByGroup[`${playbackId}-team-mgmt`] = side;
  };
  const continueBtn = document.getElementById("live-continue");
  continueBtn.onclick = async () => {
    const status = document.getElementById("live-status");
    if (blockIfPendingChanges(status)) return;
    setStatus(status, "resuming...");
    try {
      const next = await api(`/api/match/live/${state.session_id}/continue`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({stop_on_incident_for: humanControlledTeamNames()}),
      });
      jumpToTeamManagementIfIncident(next);
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
  // "Skip to next substitution" in the live/pausable context: the pause
  // checkpoints (LIVE_MATCH_CHECKPOINTS in webapp.py, e.g. 20'/40'/60'/70')
  // ARE the substitution opportunities - each `.../continue` call already
  // advances to exactly the next one and stops there (never further), so
  // this button is just that one call, not a search/loop. From 22' this
  // lands on 40' and stops (offering the chance to sub, whether or not you
  // take it); from 41' it lands on 60' and stops - always exactly the next
  // checkpoint, never skipping past one looking for something "more
  // interesting" to happen first (except a human-side red card/injury,
  // which can still interrupt it earlier - see `stop_on_incident_for`).
  document.getElementById("live-auto-to-sub").onclick = async () => {
    const status = document.getElementById("live-status");
    if (blockIfPendingChanges(status)) return;
    setStatus(status, "advancing to the next substitution point...");
    try {
      const next = await api(`/api/match/live/${state.session_id}/continue`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({stop_on_incident_for: humanControlledTeamNames()}),
      });
      jumpToTeamManagementIfIncident(next);
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
  // "Skip to end of match" - repeatedly calls the exact same `.../continue`
  // endpoint "Resume play" uses, one checkpoint at a time, until the match
  // reports finished - no backend change needed, this is just doing
  // several of the same round-trips the user would otherwise click
  // through one at a time. Unlike the plain report's "Skip to end" (which
  // instantly reveals an already-fully-simulated event list), this one
  // actually drives the match to completion first, then reveals it.
  //
  // A real, must-fix bug this had: a decision-team's own penalty pauses
  // `advance_to` server-side (see `_pending_penalty`) - `.../continue`
  // then just returns the SAME unfinished state again and again (the
  // server won't advance past a pending decision on its own), so this
  // loop never terminated and eventually the browser gave up on the
  // flood of identical requests ("Failed to fetch"). Fixed by resolving
  // any pending penalty with "auto" (the same "let the AI decide" quick
  // dismiss the manual button already offers) before each `.../continue`
  // call - skip-to-end is an explicit "I don't want to make these calls
  // right now" action, so auto-deciding every one of them while skipping
  // is the correct behavior, not a workaround.
  document.getElementById("live-skip-to-end").onclick = async () => {
    const status = document.getElementById("live-status");
    if (blockIfPendingChanges(status)) return;
    let current = state;
    let guard = 0;
    try {
      while (!current.finished && !current.stopped_for_incident && guard < 2000) {
        guard += 1;
        setStatus(status, "skipping to the end of the match...");
        if (current.pending_penalty) {
          current = await api(`/api/match/live/${current.session_id}/decide_penalty`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({choice: "auto"}),
          });
        } else {
          current = await api(`/api/match/live/${current.session_id}/continue`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({stop_on_incident_for: humanControlledTeamNames()}),
          });
        }
      }
      // A human-side red card/injury interrupted the skip (new) - stop
      // here and show the team-management screen, exactly like "Resume
      // play"/"Skip to next substitution point" do, instead of silently
      // skipping straight past it to the end of the match.
      if (!current.finished && !current.stopped_for_incident) {
        throw new Error("the match didn't reach full time within a reasonable number of steps - this is a real bug, not expected.");
      }
      jumpToTeamManagementIfIncident(current);
      renderLiveMatchState(current, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

// Drag-and-drop wiring for `liveTeamPitchHtml`'s overlay markers/bench
// chips - HTML5 native drag-and-drop on plain `<div>`s (not SVG internals,
// which have inconsistent native-drag support across browsers) for mouse/
// trackpad, PLUS a parallel touch-event fallback (new - HTML5 DnD doesn't
// fire at all on touch devices) sharing the exact same drop logic, so a
// phone/tablet user gets the same drag-to-substitute/drag-to-swap, not just
// the kept click-based buttons. Dropping a bench chip onto an on-field
// marker queues a pending substitute; dropping one on-field marker onto
// another queues a pending swap. Both are PREVIEW ONLY (see
// `previewLineupFor`) - `rerenderThis` just redraws the same still-paused
// state with the updated pending queue, no API call.
function wireLiveTeamPitchDnD(box, state, rerenderThis) {
  let dragged = null;
  const pitchWraps = box.querySelectorAll(".live-team-pitch");
  const clearDragVisuals = () => {
    pitchWraps.forEach(wrap => wrap.classList.remove("drag-invalid-target"));
    box.querySelectorAll(".live-pitch-marker.drag-over").forEach(m => m.classList.remove("drag-over"));
  };
  const beginDrag = (el) => {
    dragged = {kind: el.dataset.kind, side: el.dataset.side, id: el.dataset.id, position: el.dataset.position};
    // Dim/mark the OTHER side's pitch as an invalid drop target for the
    // whole drag, not just per-marker - a drag always stays within one
    // team, same as the real rugby substitution/swap mechanic.
    pitchWraps.forEach(wrap => wrap.classList.toggle("drag-invalid-target", wrap.dataset.side !== dragged.side));
  };
  const dropOnto = (targetEl) => {
    const ok = dragged && targetEl && targetEl.classList.contains("live-pitch-marker") && targetEl.dataset.side === dragged.side;
    if (ok) {
      const side = targetEl.dataset.side;
      if (dragged.kind === "bench") {
        addPendingAction(state, side, {type: "substitute", position: targetEl.dataset.position, benchPlayerId: dragged.id});
      } else if (dragged.kind === "onfield" && dragged.position !== targetEl.dataset.position) {
        addPendingAction(state, side, {type: "swap", positionA: dragged.position, positionB: targetEl.dataset.position});
      }
    }
    dragged = null;
    clearDragVisuals();
    if (ok) rerenderThis();
  };

  box.querySelectorAll(".live-pitch-marker[draggable='true'], .live-bench-chip[draggable='true']").forEach(el => {
    el.ondragstart = (ev) => {
      beginDrag(el);
      ev.dataTransfer.effectAllowed = "move";
      ev.dataTransfer.setData("text/plain", el.dataset.id);
    };
    el.ondragend = () => { dragged = null; clearDragVisuals(); };
    // Touch fallback - no native HTML5 drag events on touch devices.
    // `touchmove`'s `preventDefault()` stops the page itself from
    // scrolling while actively dragging a marker/chip.
    el.ontouchstart = () => beginDrag(el);
    el.ontouchmove = (ev) => {
      if (!dragged) return;
      ev.preventDefault();
      const touch = ev.touches[0];
      const under = document.elementFromPoint(touch.clientX, touch.clientY)?.closest(".live-pitch-marker");
      box.querySelectorAll(".live-pitch-marker.drag-over").forEach(m => { if (m !== under) m.classList.remove("drag-over"); });
      if (under && dragged.side === under.dataset.side) under.classList.add("drag-over");
    };
    el.ontouchend = (ev) => {
      if (!dragged) return;
      const touch = ev.changedTouches[0];
      const under = document.elementFromPoint(touch.clientX, touch.clientY)?.closest(".live-pitch-marker");
      dropOnto(under);
    };
  });
  box.querySelectorAll(".live-pitch-marker").forEach(el => {
    el.ondragover = (ev) => { if (dragged && dragged.side === el.dataset.side) ev.preventDefault(); };
    el.ondragenter = () => { if (dragged && dragged.side === el.dataset.side) el.classList.add("drag-over"); };
    el.ondragleave = () => el.classList.remove("drag-over");
    el.ondrop = (ev) => { ev.preventDefault(); dropOnto(el); };
  });
}

// "Save team" - replays the queued pending actions, in order, against the
// real `/substitute`/`/swap` endpoints (same ones the old click-based
// buttons already use), then re-renders from the fresh server state.
// Any action the server rejects (e.g. the 8-sub cap reached between
// queuing the drag and saving) stops the replay there - already-applied
// actions stay applied (the server already committed them), the rest stay
// queued so the user can see what's left and decide to discard it.
async function saveLivePendingTeam(state, side, boxId, onFinished, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler) {
  const status = document.getElementById("live-status");
  const key = livePendingKeyFor(state, side);
  const queue = (livePendingActions[key] || []).slice();
  setStatus(status, "saving team changes...");
  let current = state;
  try {
    while (queue.length) {
      const action = queue[0];
      if (action.type === "substitute") {
        current = await api(`/api/match/live/${current.session_id}/substitute`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          // A pre-kickoff edit (see `renderPreMatchScreen`) is real team
          // SELECTION, not an in-match replacement - it shouldn't cost one
          // of the real 8 substitutions (see `apply_substitution`'s own
          // `count_as_substitution` docstring).
          body: JSON.stringify({
            team: side, position: action.position, bench_player_id: action.benchPlayerId,
            count_as_substitution: !isPreKickoffState(current),
          }),
        });
      } else {
        current = await api(`/api/match/live/${current.session_id}/swap`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({team: side, position_a: action.positionA, position_b: action.positionB}),
        });
      }
      queue.shift();
      livePendingActions[key] = queue;
    }
    delete livePendingActions[key];
    setStatus(status, "");
    renderLiveMatchState(current, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
  } catch (e) {
    showError(status, "Could not save all changes: " + e.message);
    renderLiveMatchState(current, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview, competitionKey, monteCarloHandler);
  }
}

// A self-contained HTML file (inlined CSS, no external requests) of
// whatever's currently in a report box - the live web UI already renders
// this, this just freezes one view into a file you can keep/share/open
// offline without the server running.
const SNAPSHOT_CSS = `
:root{--bg:#0f1613;--panel:#182622;--accent:#4caf7d;--text:#e8f1ec;--muted:#9fb8ad;--border:#2a3d36}
body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,Segoe UI,Roboto,sans-serif;padding:24px}
h1{font-size:1.3rem}h3,h4{margin-top:24px}
#scoreline{font-size:1.4rem;margin:10px 0}
#events{max-height:600px;overflow-y:auto;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px;font-size:0.85rem}
#events div{padding:2px 0}
table.stats{border-collapse:collapse;margin-top:12px;width:100%}
table.stats th,table.stats td{border:1px solid var(--border);padding:6px 8px;font-size:0.82rem;text-align:left}
.muted{color:var(--muted);font-size:0.8rem}
.match-link{background:none;border:none;color:var(--text);text-decoration:underline;cursor:default;padding:2px 0;font:inherit}
`;

function downloadHtmlSnapshot(title, bodyHtml, filenameBase) {
  const doc = `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title>` +
    `<style>${SNAPSHOT_CSS}</style></head><body><h1>${title}</h1>${bodyHtml}` +
    `<p class="muted">Static snapshot from What If Rugby Edition - generated ${new Date().toISOString()}.</p>` +
    `</body></html>`;
  const blob = new Blob([doc], {type: "text/html"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${filenameBase.replace(/[^A-Za-z0-9]+/g, "_") || "report"}.html`;
  a.click();
  URL.revokeObjectURL(url);
}

function snapshotButtonHtml(id) {
  return `<div class="row"><button id="${id}">Download as standalone HTML file</button></div>`;
}

// ===================== Paced event reveal (client-side only) ===============
// The server always computes a match's full event list in one shot (a
// finished match report, or whatever's happened up to the current live
// pause point) - this purely animates *revealing* it, a short delay
// between each line instead of dumping the whole list at once, plus
// "skip to next substitution" (jump the reveal cursor to the next event
// whose text mentions a substitution or injury - see match_engine.py's
// commentary wording: "Substitution:", "Tactical substitution:", or
// "Injury: ... comes on."/"no replacements left") and "skip to end"
// (reveal everything immediately - the fast path, not the only path).
const SUB_EVENT_RE = /substitution|injury/i;

// Matches a successful scoring event's commentary text ONLY - a converted
// try, a slotted conversion, a kicked penalty, or a successful drop goal
// (see match_engine.py's exact wording: "TRY! ... crosses the
// whitewash...", "... slots the conversion.", "... kicks the penalty.",
// "DROP GOAL! ... drops a goal.") - deliberately NOT a missed
// conversion/penalty ("... drifts wide."/"... is off target."), which
// should stay silent.
const SCORE_EVENT_RE = /^TRY!|slots the conversion\.|kicks the penalty\.|^DROP GOAL!/;

// A short (~2.5s) stadium crowd-cheer burst for a qualifying score - never
// the full ~37s recording (real matches don't have 35-second gaps between
// scores). `.play()` is wrapped so a browser blocking autoplay (no prior
// user gesture) is a silent no-op, not an error.
function playCheerSound() {
  try {
    const audio = new Audio("/sfx/crowd_cheer.ogg");
    audio.play().catch(() => {});
    setTimeout(() => { try { audio.pause(); } catch (e) {} }, 2500);
  } catch (e) {}
}

// Whether a just-revealed scoring event should trigger the crowd-cheer sfx:
// - At a neutral venue (`homeAdvantageFor` falsy - no real home side,
//   e.g. Nations Championship finals, most World Cup matches, Friendly/
//   Draft/custom matches), either team's score cheers.
// - In a match with a genuine real-world home side, ONLY that home team's
//   score cheers - the away/visiting side stays silent, matching real
//   stadium atmosphere rather than a blanket "any score cheers" rule.
function shouldPlayCheer(event, homeAdvantageFor) {
  if (!event || !SCORE_EVENT_RE.test(event.text)) return false;
  if (!homeAdvantageFor) return true;
  return event.team === homeAdvantageFor;
}

function formatEventLine(e) {
  return `<div>[${e.minute}'] ${e.text} (${e.score_home}-${e.score_away})</div>`;
}

// The score AS OF the reveal cursor - i.e. the score after the last event
// actually revealed so far, not the match's true/final score. Each
// `CommentaryEvent` already carries a running score snapshot
// (`score_home`/`score_away`, see `match_engine.py`), so this is just
// "whatever the most recently revealed event says the score was", or 0-0
// if nothing has been revealed yet (cursor 0, kickoff).
function scoreAtCursor(events, cursor) {
  if (cursor <= 0 || !events.length) return {home: 0, away: 0};
  const e = events[Math.min(cursor, events.length) - 1];
  return {home: e.score_home, away: e.score_away};
}

// The zone (see `CommentaryEvent.zone` - "home_22"/"midfield"/"away_22")
// AS OF the reveal cursor, same "most recently revealed event" convention
// as `scoreAtCursor` - `null` before anything's been revealed yet.
function zoneAtCursor(events, cursor) {
  if (cursor <= 0 || !events.length) return null;
  return events[Math.min(cursor, events.length) - 1].zone || null;
}

// A simple, non-SVG/canvas "where is play happening" indicator - three
// plain segments (Home 22 / Midfield / Away 22), one highlighted via a CSS
// class. Phase 1 of a planned simple-to-complex territory visualization
// (see `MATCH_ENGINE_MODEL.md` item 3) - deliberately coarse, matching the
// engine's own 3-zone model exactly, nothing fancier promised yet.
function zoneBarHtml(id) {
  return `<div class="zone-bar" id="${id}">
    <div class="zone-segment" data-zone="home_tryline">Home line</div>
    <div class="zone-segment" data-zone="home_22">Home 22</div>
    <div class="zone-segment" data-zone="midfield">Midfield</div>
    <div class="zone-segment" data-zone="away_22">Away 22</div>
    <div class="zone-segment" data-zone="away_tryline">Away line</div>
  </div>`;
}

// Looked up by a naming convention (`<events-el-id minus "-events"> +
// "-zonebar"`) rather than threaded through as an extra parameter at every
// `pacedEventReveal`/`startPacedReveal` call site - purely additive: a
// caller that never rendered a zone-bar div simply finds nothing to
// update and this is a silent no-op.
function updateZoneBar(eventsEl, events, cursor) {
  if (!eventsEl || !eventsEl.id) return;
  const bar = document.getElementById(eventsEl.id.replace(/-events$/, "-zonebar"));
  if (!bar) return;
  const zone = zoneAtCursor(events, cursor);
  bar.querySelectorAll(".zone-segment").forEach(seg => {
    seg.classList.toggle("active", zone != null && seg.dataset.zone === zone);
  });
}

// -- Pitch diagram (all 30 players, positions DERIVED from zone/side -----
// not simulated - see MATCH_ENGINE_MODEL.md item 3/section 24 of the
// project plan). Coordinate system: x in [0,150] (0 = home try line, 150 =
// away try line, matching `Zone`'s own left-to-right order - a real rugby
// pitch is roughly 100m x 70m, ~1.43:1, so a 150x100 viewBox is a close,
// simple stand-in), y in [0,100] (0 = left touchline, 100 = right
// touchline, matching `Side`). `preserveAspectRatio` is left at its
// default ("xMidYMid meet") everywhere below - NOT "none" - so a circle
// drawn in this coordinate space always renders as an actual circle
// (letterboxed if the container's own aspect ratio doesn't exactly match,
// never stretched into an oval).
const ZONE_X = {home_tryline: 8, home_22: 33, midfield: 75, away_22: 117, away_tryline: 142};
const SIDE_Y = {left: 25, middle: 50, right: 75};

// A stylized "generic phase of play" formation, NOT a simulated/tracked
// position - the same honesty convention `attribute_mapping.py`'s
// heuristics already use elsewhere in this project. `dx` is always
// relative to this team's OWN try line (negative = further back toward
// it - applied via each team's fixed `xSign` in `computePlayerPositions`,
// never flipped by who currently has the ball) and `dy` is relative to
// the ball's current `Side` (0 = right on the ball's lateral position,
// negative = toward the LEFT touchline, positive = toward the RIGHT
// touchline).
//
// Grounded in real rugby union tactical shape (cross-checked against
// rugbyslate.com's defending/attacking/backs-moves articles and
// uprugbyacademy.com's 1-3-3-1 system guide, not invented - see this
// project's plan notes for the specific pages and concepts checked):
// attack and defense are two genuinely DIFFERENT shapes - not mirror
// images of each other, and not the same table reused for both.
//
// ATTACK is a staggered pod shape (rugbyslate's "backs moves"/1-3-3-1
// system): forwards in tight pockets close to the ball, half-backs/
// centres/wings progressively deeper, fullback deepest of all (~10-14m
// behind). The backline stays fairly narrow through the forwards/centres
// (shape width is mostly carried by the wings, who swing in late) - this
// is deliberate, not a bug: real attacking width research (Hudl's
// Rugby Championship analysis) puts a team's actual attacking shape width
// around 10-15m, carried by depth/pod positioning more than by every back
// standing out wide.
//
// DEFENSE, per rugbyslate's own "drift defence"/"blitz defence" articles,
// is the one that must be WIDE, not narrow: a real defensive line marks
// the attack's own width player-for-player (a blitz line is "hard and
// fast... negating the overlap" by meeting each attacker 1-on-1; a drift
// line shifts the whole line outward to cover the ball once it's passed)
// - if the defense stayed bunched near the ball the way an earlier version
// of this table had it, a real team could simply pass to the edge and
// beat an unmarked defender 1-on-1, exactly the failure mode reported
// against this diagram. Fixed: DEFENSE's backline (fly-half through
// outside centre) now spreads AT LEAST as wide as ATTACK's own backline
// (matching the "cover the overlap" principle), while staying flat/shallow
// in depth (within a few metres of the gain line - a real blitz/drift line
// doesn't retreat, it's the fullback alone who drops back 8-12m to cover
// kicks). Same depth ORDER in both tables (front row -> back row ->
// half-backs -> centres -> wings -> fullback), genuinely different
// magnitudes rather than a negated copy of one table - so averaging across
// many attack/defense events still shows real depth variation instead of
// cancelling toward a flat line (the original bug this diagram had).
// (~1.9 diagram units per metre of real pitch length, ~1.4 per metre of
// width - derived from this diagram's own `ZONE_X`/pitch-width scale.)
// Forward-position offsets below are 2x their originally-researched
// magnitude (confirmed via a direct distance trace: at the original scale
// most forward pairs landed under ~6.4 diagram units apart - less than the
// rendered dot's own diameter, `playerDotMarkup`'s `r="3.2"` - so the pod
// visually read as one overlapping blob rather than 8 distinguishable
// positions, flagged directly by the user). Doubling is a uniform scale
// (every forward-forward distance scales by exactly 2x), so the real
// depth-order/pod SHAPE this table's own research comment above describes
// is unchanged - only legibility against the dot's own fixed rendered size
// improved. Scrum/lineout get their own genuinely tight, untouched tables
// (`EXPERIMENTAL_SCRUM_FORMATION`/`EXPERIMENTAL_LINEOUT_FORMATION`/
// `LINEOUT_FORMATION`) - real rugby IS that tight there, and only there.
const ATTACK_FORMATION = {
  "Loosehead Prop": {dx: -3, dy: -8}, "Hooker": {dx: 0, dy: 0}, "Tighthead Prop": {dx: -3, dy: 8},
  "Lock (4)": {dx: -10, dy: -6}, "Lock (5)": {dx: -10, dy: 6},
  "Blindside Flanker": {dx: -6, dy: -13}, "Openside Flanker": {dx: -6, dy: 13}, "Number 8": {dx: -11, dy: 0},
  "Scrum-half": {dx: -2, dy: 1.5},
  "Fly-half": {dx: -9, dy: -3},
  "Inside Centre": {dx: -11, dy: -6}, "Outside Centre": {dx: -13.5, dy: 8},
  "Left Wing": {dx: -14, dy: -34, farDy: -40},
  "Right Wing": {dx: -14, dy: 34, farDy: 40},
  "Fullback": {dx: -23, dy: 0.5},
};
// Same 2x forward-spacing recalibration as `ATTACK_FORMATION` above, same
// reason (dot-size legibility, uniform scale, shape/order unchanged).
const DEFENSE_FORMATION = {
  "Loosehead Prop": {dx: -2, dy: -8}, "Hooker": {dx: -1, dy: 0}, "Tighthead Prop": {dx: -2, dy: 8},
  "Lock (4)": {dx: -4, dy: -6}, "Lock (5)": {dx: -4, dy: 6},
  "Blindside Flanker": {dx: -7, dy: -13}, "Openside Flanker": {dx: -7, dy: 13}, "Number 8": {dx: -6, dy: 0},
  "Scrum-half": {dx: -1.5, dy: 1.5},
  "Fly-half": {dx: -3, dy: -6},
  "Inside Centre": {dx: -4, dy: -11}, "Outside Centre": {dx: -5, dy: 16},
  "Left Wing": {dx: -3, dy: -34, farDy: -40},
  "Right Wing": {dx: -3, dy: 34, farDy: 40},
  "Fullback": {dx: -19, dy: 0.5},
};

// Forwards vs backs, for the tactic-shape modifiers below - same grouping
// `models/position.py`'s own `FORWARDS`/`BACKS` sets use server-side.
const PITCH_FORWARD_POSITIONS = new Set([
  "Loosehead Prop", "Hooker", "Tighthead Prop", "Lock (4)", "Lock (5)",
  "Blindside Flanker", "Openside Flanker", "Number 8",
]);

// Per-event, per-team text describing which specific real decision is
// currently in effect for THAT team, straight off the event's own text -
// used to pick a genuinely different snapshot formation for a penalty's
// real outcome (kick to touch / quick tap / posts attempt), not just the
// generic attack/defense shape, matching the real mechanic the engine
// itself resolves (`_apply_penalty_decision`). Checked against `e.text`
// AND `e.team` (the penalty's own attacking side), so only that side's
// snapshot changes - the opponent still uses its normal defensive shape.
function penaltyFormationKind(e, teamName) {
  if (!e.text || e.team !== teamName) return null;
  if (e.text.includes("kick to the corner")) return "touch";
  if (e.text.includes("quick tap")) return "quick_tap";
  if (e.text.includes("opt for a scrum instead of the kick")) return "scrum";
  if (e.text.includes("kicks the penalty") || e.text.includes("penalty attempt is off target")) return "posts";
  return null;
}

// A conversion/penalty-goal attempt's real decided outcome, straight off
// the engine's own real commentary text (`_score_try`/`_apply_penalty_decision`
// in match_engine.py) - the engine already rolls and resolves a real
// success/fail for both ("slots the conversion"/"conversion drifts wide",
// "kicks the penalty"/"penalty attempt is off target"); this never changes
// that roll, it only reads which way it already went.
function kickAttemptInfo(e) {
  const text = e.text || "";
  if (text.includes("slots the conversion") || text.includes("conversion drifts wide")) {
    return {type: "conversion", success: text.includes("slots the conversion")};
  }
  if (text.includes("kicks the penalty") || text.includes("penalty attempt is off target")) {
    return {type: "penalty", success: text.includes("kicks the penalty")};
  }
  return null;
}

// Real rugby law for a conversion: the kick must be taken from a point on
// the line through the exact spot the try was grounded, perpendicular to
// the try line - the kicker may choose how far back along THAT line, never
// an arbitrary spot. `e.zone`/`e.side` on a conversion's own event are the
// real zone/side the try was scored at (no zone/side advance happens
// between a try's own event and its conversion event - see `_score_try` -
// so this is real simulated data, not an approximation); a wide-touchline
// try correctly produces a difficult, acute-angle attempt from near that
// same touchline, a central try an easy, straight-on one. A penalty-goal
// attempt has no such rule - the kick spot is simply wherever the penalty
// was actually awarded, same zone/side convention.
function kickTrajectory(e, info, homeName) {
  const tryLineX = ZONE_X[e.zone] ?? 75;
  const isHome = e.team === homeName;
  // Which GOAL a team kicks at must be a pure function of team identity
  // (home always kicks toward the away try line, away always toward the
  // home try line - exactly the same source of truth the try-grounding fix
  // uses, `hero.isHome`) - never re-derived from a threshold on the kick
  // spot's own x-position. The old `atHomeEnd = tryLineX < 75` thresholding
  // happened to agree with team identity for a normal attacking-zone kick
  // (a team naturally only finds itself kicking for goal from deep in the
  // OPPONENT's territory), but broke in two real, reproducible cases: (1)
  // ANY midfield kick (`tryLineX === 75` resolves to `away_tryline`
  // regardless of which team is actually kicking, so an away team's
  // midfield penalty incorrectly flew toward their OWN attacking end's
  // mirror), and (2) a rare long-range counterattack try scored while the
  // zone label was still on the scorer's own side - the try itself grounds
  // correctly (via the `hero.isHome`-based override, see the try sequence
  // above) but the immediately-following conversion (same zone, by design -
  // no zone advance between a try and its conversion) would then aim at the
  // WRONG end relative to where the try just visually grounded. This was
  // the user's own reported bug: the same team's 2-point and 3-point
  // attempts sometimes aimed at different goals within one half.
  const postX = isHome ? ZONE_X.away_tryline : ZONE_X.home_tryline;
  const spotY = SIDE_Y[e.side] ?? 50;
  // The kick must start from the exact spot the kicker's own dot is drawn
  // at this frame - `computeExperimentalPlayerPositions`/
  // `computePlayerPositions` always place the kicking team's stand-in
  // kicker at the "Fly-half" slot of `POSTS_KICK_FORMATION` (its smallest
  // `dx` magnitude - the closest dot to the anchor), anchored on the real
  // event zone/side (`x0`/`y0`), never on a separately-invented "near the
  // posts" spot. This used to be computed independently as `postX +/- 9`,
  // which only coincidentally lined up with the kicker dot when the event
  // zone happened to already be right next to the try line - for any
  // other zone (e.g. a kickable penalty in the attacking 22, well short of
  // the line) the two drifted apart by double digits, so the ball visibly
  // didn't start at the kicker. Fixed to reuse the exact same anchor/offset
  // formula instead of a second approximation.
  const kickerOffset = POSTS_KICK_FORMATION["Fly-half"];
  const kickX = clamp(tryLineX + kickerOffset.dx * (isHome ? 1 : -1), 3, 147);
  const kickY = clamp(spotY + kickerOffset.dy, PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS, 100 - PITCH_PLAY_MARGIN - PITCH_DOT_RADIUS);
  let endY;
  if (info.success) {
    endY = 50;
  } else if (spotY < 50) {
    endY = 50 - (GOAL_POST_HALF_WIDTH + 4);
  } else if (spotY > 50) {
    endY = 50 + (GOAL_POST_HALF_WIDTH + 4);
  } else {
    endY = 50 + (GOAL_POST_HALF_WIDTH + 5);
  }
  return {kick: {x: kickX, y: kickY}, end: {x: postX, y: clamp(endY, PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS, 100 - PITCH_PLAY_MARGIN - PITCH_DOT_RADIUS)}};
}

function kickTrajectoryMarkup(traj, success) {
  const midY = (traj.kick.y + traj.end.y) / 2 - 6;
  const midX = (traj.kick.x + traj.end.x) / 2;
  return `<path d="M ${traj.kick.x},${traj.kick.y} Q ${midX},${midY} ${traj.end.x},${traj.end.y}" class="pitch-kick-path ${success ? "pitch-kick-good" : "pitch-kick-miss"}"/>`;
}

// A lineout (kicked to touch): both teams' forwards form two parallel
// lines a few metres apart, backs well back out of the way - a real,
// distinctly different shape from open play, not the generic attack/
// defense table.
const LINEOUT_FORMATION = {
  "Loosehead Prop": {dx: -1, dy: -3}, "Hooker": {dx: -1, dy: 0}, "Tighthead Prop": {dx: -1, dy: 3},
  "Lock (4)": {dx: -1, dy: -1.5}, "Lock (5)": {dx: -1, dy: 1.5},
  "Blindside Flanker": {dx: -1, dy: -4.5}, "Openside Flanker": {dx: -1, dy: 4.5}, "Number 8": {dx: -1, dy: 6},
  "Scrum-half": {dx: -3, dy: -8},
  "Fly-half": {dx: -9, dy: 0}, "Inside Centre": {dx: -11, dy: 0}, "Outside Centre": {dx: -13, dy: 0},
  "Left Wing": {dx: -14, dy: -34, farDy: -40}, "Right Wing": {dx: -14, dy: 34, farDy: 40},
  "Fullback": {dx: -20, dy: 0.5},
};
// A quick tap: the whole attacking shape is already flat and engaged
// right around the ruck/mark, closer than a normal open-play phase - a
// real, immediate, no-time-to-reset shape.
const QUICK_TAP_FORMATION = {
  "Loosehead Prop": {dx: -0.5, dy: -2}, "Hooker": {dx: 0, dy: 0}, "Tighthead Prop": {dx: -0.5, dy: 2},
  "Lock (4)": {dx: -1.5, dy: -1.5}, "Lock (5)": {dx: -1.5, dy: 1.5},
  "Blindside Flanker": {dx: -1, dy: -3}, "Openside Flanker": {dx: -1, dy: 3}, "Number 8": {dx: -2, dy: 0},
  "Scrum-half": {dx: -0.5, dy: 1},
  "Fly-half": {dx: -3, dy: -2}, "Inside Centre": {dx: -4, dy: -4}, "Outside Centre": {dx: -5, dy: 5},
  "Left Wing": {dx: -8, dy: -20, farDy: -30}, "Right Wing": {dx: -8, dy: 20, farDy: 30},
  "Fullback": {dx: -14, dy: 0.5},
};
// A place-kick at goal: the kicker's own team mostly hangs back onside,
// clustered behind/around the kick - a real, static "waiting on the kick"
// shape, nothing like a phase of open play.
const POSTS_KICK_FORMATION = {
  "Loosehead Prop": {dx: -4, dy: -2}, "Hooker": {dx: -4, dy: 0}, "Tighthead Prop": {dx: -4, dy: 2},
  "Lock (4)": {dx: -5, dy: -1.5}, "Lock (5)": {dx: -5, dy: 1.5},
  "Blindside Flanker": {dx: -6, dy: -3}, "Openside Flanker": {dx: -6, dy: 3}, "Number 8": {dx: -6, dy: 0},
  "Scrum-half": {dx: -3, dy: -5},
  "Fly-half": {dx: -2, dy: 0}, "Inside Centre": {dx: -7, dy: -4}, "Outside Centre": {dx: -7, dy: 4},
  "Left Wing": {dx: -8, dy: -16, farDy: -20}, "Right Wing": {dx: -8, dy: 16, farDy: 20},
  "Fullback": {dx: -10, dy: 0.5},
};

// Deterministic pseudo-random in [0,1) from a string seed (same event +
// same player always renders identically on replay/re-render - this is a
// visual-variety device, not a second simulation, so it must be stable,
// not re-rolled every paint) - a plain string hash (FNV-1a-ish), not a
// cryptographic one, that's all this needs.
function seededRandom01(seed) {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 100000) / 100000;
}

// Real phase-of-play variety, closing the "every phase looks like the
// identical choreographed set-piece" gap: a team's own real tactical
// tendency biases which of two genuinely different shapes it uses THIS
// phase, but doesn't lock it to always the same one - a forward-heavy
// team mostly (not always) crashes it up through the pods; a backs-heavy
// team mostly spreads it wide - picked fresh per phase (seeded by this
// event's own minute+team, so it's a real "different phase, different
// call" feel across a match, not one frozen shape, while staying
// deterministic on replay).
// Same 2x forward-spacing recalibration, same reason.
const ATTACK_WIDE_FORMATION = {
  "Loosehead Prop": {dx: -3, dy: -10}, "Hooker": {dx: 0, dy: 0}, "Tighthead Prop": {dx: -3, dy: 10},
  "Lock (4)": {dx: -10, dy: -8}, "Lock (5)": {dx: -10, dy: 8},
  "Blindside Flanker": {dx: -6, dy: -16}, "Openside Flanker": {dx: -6, dy: 16}, "Number 8": {dx: -10, dy: 0},
  "Scrum-half": {dx: -2, dy: 2},
  "Fly-half": {dx: -8, dy: -9},
  "Inside Centre": {dx: -9, dy: -16}, "Outside Centre": {dx: -10, dy: 20},
  "Left Wing": {dx: -10, dy: -40, farDy: -45},
  "Right Wing": {dx: -10, dy: 40, farDy: 45},
  "Fullback": {dx: -22, dy: 0.5},
};
// Same 2x forward-spacing recalibration, same reason.
const DEFENSE_PRESS_FORMATION = {
  "Loosehead Prop": {dx: -1, dy: -7}, "Hooker": {dx: -0.6, dy: 0}, "Tighthead Prop": {dx: -1, dy: 7},
  "Lock (4)": {dx: -2, dy: -6}, "Lock (5)": {dx: -2, dy: 6},
  "Blindside Flanker": {dx: -3, dy: -13}, "Openside Flanker": {dx: -3, dy: 13}, "Number 8": {dx: -3, dy: 0},
  "Scrum-half": {dx: -1, dy: 1.5},
  "Fly-half": {dx: -1.5, dy: -7},
  "Inside Centre": {dx: -2, dy: -10}, "Outside Centre": {dx: -2.5, dy: 12},
  "Left Wing": {dx: -2, dy: -30, farDy: -36},
  "Right Wing": {dx: -2, dy: 30, farDy: 36},
  "Fullback": {dx: -18, dy: 0.5},
};

// Which real commentary phrase goes with which real shape mismatch - a
// defense that gets beaten a specific way SHOULD look like it was shaped
// wrong for that break, not just "a defender happened to be a bit off" -
// this ties the diagram directly to what the engine itself actually
// resolved that phase, never a random coincidence dressed up as insight.
function forcedPhaseVariants(text) {
  if (!text) return null;
  if (text.includes("steps the last defender") || text.includes("cross-field kick") || text.includes("chips over the onrushing")) {
    // A real wide/edge break - the defense was caught in a narrow PRESS
    // shape with the edge undermanned, whichever shape the attack used.
    return {defense: "press"};
  }
  if (text.includes("picks up from the base") || text.includes("peels off the back of") || text.includes("grubbers it through")) {
    // A real tight/middle break - the defense had drifted/spread WIDE,
    // leaving the middle exposed to a crash-ball/pick-and-go score.
    return {attack: "crash", defense: "cover"};
  }
  if (text.includes("sniffs out a gap and snipes") || text.includes("jackals over the ball")) {
    return {attack: "crash"};
  }
  return null;
}

// Scales/shifts a base `{dx, dy}` offset by this team's own REAL, live
// tactical tendency (see `CommentaryEvent.home_attack_shape`/etc.) -
// turns the generic attack/defense tables above into a genuinely
// different shape per team identity, not one fixed diagram reused for
// every match regardless of tactics. Tuned to be a real, visible shift
// at the +/-1 extremes (a manager-chosen tactic, or a strong attribute-
// derived tendency) while staying close to the original researched
// shape at 0 (no tendency either way) - the SAME formulas this project's
// probability-formula passes already use for "a modest, bounded nudge",
// not an invented multiplier chasing a specific look.
function tacticAdjustedOffset(position, isNear, side, attackShape, defensiveStyle, kickTendency, variant) {
  const baseTable = isNear
    ? (variant === "wide" ? ATTACK_WIDE_FORMATION : ATTACK_FORMATION)
    : (variant === "press" ? DEFENSE_PRESS_FORMATION : DEFENSE_FORMATION);
  const base = baseTable[position];
  if (!base) return {dx: 0, dy: 0};
  let dx = base.dx;
  let dy = (base.farDy !== undefined && !isNear) ? base.farDy : base.dy;
  const isBack = !PITCH_FORWARD_POSITIONS.has(position);
  if (isNear) {
    // Attacking: `attack_shape_tendency` > 0 is forward-heavy (the real
    // pick-and-go/driving-maul identity - the backline holds even
    // narrower while the pack does the work), < 0 is backs-heavy (the
    // backline spreads wider to use it). Forwards' own pod width is left
    // alone - their real tactical difference is in HOW OFTEN they carry,
    // not where they stand.
    if (isBack) dy *= (1 - attackShape * 0.3);
    // `kick_tendency` > 0 (kick-heavy) drops the back three a little
    // deeper - genuinely positioned to launch/cover a territorial kick,
    // not just stand flat in the attacking line.
    if (position === "Fullback" || position === "Left Wing" || position === "Right Wing") {
      dx -= kickTendency * 3;
    }
  } else {
    // Defending: `defensive_style` > 0 is blitz (a flatter, more
    // aggressive line - less retreat toward their own line); < 0 is
    // drift (a patient line that shifts bodily toward the ball's current
    // side as it's worked across - a real, visible lateral shift, not
    // just a different depth).
    dx *= (1 - Math.max(0, defensiveStyle) * 0.3);
    if (defensiveStyle < 0 && side !== "middle") {
      dy += Math.abs(defensiveStyle) * 6 * (side === "left" ? -1 : 1);
    }
  }
  return {dx, dy};
}

// One {name, position, x, y, isHome} per player (30 total) for a single
// revealed event - `e`'s own `zone`/`side`/`team` AND each side's real
// live tactical tendency (`home_attack_shape`/`away_defensive_style`/etc,
// added alongside `zone`/`side` for exactly this purpose) together decide
// the shape, not a single fixed diagram. A penalty's own real decided
// outcome (`penaltyFormationKind`) overrides the generic attack/defense
// shape for whichever side it happened to with its own distinct snapshot.
function computePlayerPositions(e, homeName, awayName, homeLineup, awayLineup) {
  const x0 = ZONE_X[e.zone] ?? 75;
  const y0 = SIDE_Y[e.side] ?? 50;
  const forced = forcedPhaseVariants(e.text);
  const positions = [];
  for (const [lineup, teamName, isHome] of [[homeLineup, homeName, true], [awayLineup, awayName, false]]) {
    const isNear = teamName === e.team;
    const attackShape = (isHome ? e.home_attack_shape : e.away_attack_shape) ?? 0;
    const defensiveStyle = (isHome ? e.home_defensive_style : e.away_defensive_style) ?? 0;
    const kickTendency = (isHome ? e.home_kick_tendency : e.away_kick_tendency) ?? 0;
    const penaltyKind = penaltyFormationKind(e, teamName);
    const kickInfo = kickAttemptInfo(e);
    const specialTable = penaltyKind === "touch" ? LINEOUT_FORMATION
      : penaltyKind === "quick_tap" ? QUICK_TAP_FORMATION
      : penaltyKind === "posts" ? POSTS_KICK_FORMATION
      // A conversion attempt has no `penaltyFormationKind` of its own (it's
      // not a penalty) - reuse the same static "waiting on the kick" shape
      // for the kicking team only, same `e.team === teamName` convention
      // `penaltyFormationKind` already uses.
      : (kickInfo && e.team === teamName) ? POSTS_KICK_FORMATION
      : null;
    // Real per-phase variety, not one frozen choreography: which of two
    // genuinely different shapes this side uses THIS phase is picked
    // fresh (seeded by this event's own minute+team+role, so a replay of
    // the same match always looks the same, but different phases
    // genuinely differ) - biased by the team's own real tendency (a
    // forward-heavy team favors "crash" more often, but not every single
    // time), and FORCED to the real mismatched shape when this exact
    // event's own commentary names a specific break that only happens
    // against that real shape (see `forcedPhaseVariants`) - the engine
    // already decided the real outcome; this only makes the diagram agree
    // with it instead of coincidentally matching.
    const variantSeed = `${e.minute}|${teamName}|${isNear ? "atk" : "def"}`;
    let variant;
    if (isNear) {
      variant = (forced && forced.attack) || (
        seededRandom01(variantSeed) < 0.5 + attackShape * 0.3 ? "crash" : "wide"
      );
    } else {
      variant = (forced && forced.defense) || (
        seededRandom01(variantSeed) < 0.5 + defensiveStyle * 0.3 ? "press" : "cover"
      );
    }
    // Home's own try line is at x=0 (HOME_TRYLINE), away's is at x=150
    // (AWAY_TRYLINE) - fixed for the whole match, independent of who's
    // attacking at any given moment.
    const xSign = isHome ? 1 : -1;
    for (const slot of lineup) {
      let dx, dy;
      if (specialTable) {
        const offsets = specialTable[slot.position] || {dx: 0, dy: 0};
        dx = offsets.dx;
        dy = (offsets.farDy !== undefined && !isNear) ? offsets.farDy : offsets.dy;
      } else {
        ({dx, dy} = tacticAdjustedOffset(slot.position, isNear, e.side, attackShape, defensiveStyle, kickTendency, variant));
        // A small, deterministic per-player scatter (seeded by this exact
        // event + player, never re-rolled on repaint) - a real rugby
        // phase is never perfectly ruler-straight the way a pure formula
        // alone renders; this is purely cosmetic noise, not a second
        // simulated signal, so it's kept small relative to any of the
        // real tactic-driven shifts above.
        const jx = (seededRandom01(`${variantSeed}|${slot.name}|x`) - 0.5) * 3;
        const jy = (seededRandom01(`${variantSeed}|${slot.name}|y`) - 0.5) * 3;
        dx += jx; dy += jy;
      }
      positions.push({
        name: slot.name, position: slot.position, isHome,
        // Old Engine twin of the Spatial Engine's `spatialLiveToViewY`
        // inset fix: this `y` clamp predates the ad-board/touchline work
        // entirely and still used its own flat `2`/`98` bounds, which sit
        // well inside the ad-board band (`PITCH_AD_BOARD_HEIGHT`) - a wide
        // tactical `dy` offset or jitter could place a marker's CENTER
        // right on top of the ad board, not just past the touchline
        // (user-reported, with a screenshot, after the Spatial Engine side
        // of this was already fixed: "iki motor için de yapmalısın").
        // `PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS` is the exact same bound
        // `spatialLiveToViewY` now maps real agent positions into, so both
        // engines' markers stay on the same side of the drawn touchline.
        x: clamp(x0 + dx * xSign, 3, 147),
        y: clamp(y0 + dy, PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS, 100 - PITCH_PLAY_MARGIN - PITCH_DOT_RADIUS),
      });
    }
  }
  return positions;
}

// Where the ball itself is, for this zone/side - just the anchor point
// every player's offset above is built from, surfaced as its own marker
// too (see `ballDotMarkup`).
function ballPosition(zone, side) {
  return {x: ZONE_X[zone] ?? 75, y: SIDE_Y[side] ?? 50};
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

// Position abbreviations for the small dot label - jersey-number-free,
// just enough to tell positions apart at a glance on a small diagram.
const POSITION_ABBREV = {
  "Loosehead Prop": "LH", "Hooker": "HK", "Tighthead Prop": "TH",
  "Lock (4)": "L4", "Lock (5)": "L5",
  "Blindside Flanker": "BF", "Openside Flanker": "OF", "Number 8": "N8",
  "Scrum-half": "SH", "Fly-half": "FH",
  "Inside Centre": "IC", "Outside Centre": "OC",
  "Left Wing": "LW", "Right Wing": "RW", "Fullback": "FB",
};

// Half the real goal posts' width in diagram units (top-down view has no
// height axis, so the posts render as two short uprights the real width
// apart, not actual poles) - used both to draw them and to judge a kicked
// attempt's real "through the posts" vs. "wide" end point. Posts stand ON
// the try line in real rugby (`ZONE_X.home_tryline`/`away_tryline`), NOT at
// the outer field edge - `kickTrajectory`'s own `postX` already uses these
// exact x values as the real ball-flight end point, so the drawn posts must
// use the same x or the ball would visibly arrive somewhere the posts
// aren't.
const GOAL_POST_HALF_WIDTH = 4;

function goalPostsSvg() {
  // Top-down view: the crossbar (seen edge-on, spanning the real post
  // width) IS the long line; each real upright - which runs straight up,
  // invisible as a line from directly above - gets a short tick at its own
  // end instead, just enough to read as "a goal frame", not literally a
  // 3-D bracket.
  const y1 = 50 - GOAL_POST_HALF_WIDTH, y2 = 50 + GOAL_POST_HALF_WIDTH;
  const xh = ZONE_X.home_tryline, xa = ZONE_X.away_tryline;
  const post = (x) => `
      <line x1="${x}" y1="${y1}" x2="${x}" y2="${y2}"/>
      <line x1="${x - 1.2}" y1="${y1}" x2="${x + 1.2}" y2="${y1}" class="pitch-posts-crossbar"/>
      <line x1="${x - 1.2}" y1="${y2}" x2="${x + 1.2}" y2="${y2}" class="pitch-posts-crossbar"/>`;
  return `<g class="pitch-posts">${post(xh)}${post(xa)}</g>`;
}

// Real rugby-union field markings, all derived proportionally from the
// SAME anchor x-values `ZONE_X`/the engine's own `Zone` model already use
// (try line at `home_tryline`/`away_tryline`, 22m line at `home_22`/
// `away_22`, halfway at `midfield`) - so none of this changes, or risks
// de-syncing from, the real player/ball coordinate system above. A real
// pitch is 100m try-line-to-try-line with a further 6-22m of in-goal at
// each end before the dead-ball line, 70m wide, with a dashed 5m line and
// solid 22m line in each in-goal-to-halfway half, a dashed 10m line each
// side of halfway, and "hash marks" (short ticks) at 5m/15m from each
// touchline running the length of the field - this fixes the earlier,
// too-plain version (which drew only the try line, 22m lines and halfway,
// with the try line placed at the outer field edge instead of a real,
// visibly inset in-goal area) to actually read as a real marked pitch.
function pitchLineX(fracFromTryline, nearHome) {
  // `fracFromTryline` is a fraction of the REAL 22m try-line-to-22m-line
  // distance (0 = on the try line, 1 = on the 22m line) - interpolated
  // using this diagram's own existing try-line/22m-line anchor points, so
  // it always lands correctly regardless of their exact values.
  const tryX = nearHome ? ZONE_X.home_tryline : ZONE_X.away_tryline;
  const twentyTwoX = nearHome ? ZONE_X.home_22 : ZONE_X.away_22;
  return tryX + (twentyTwoX - tryX) * fracFromTryline;
}
function pitchTenMetreX(nearHome) {
  // 10m in from halfway, measured along the 22m-line-to-halfway segment
  // (that segment is a real 28m in rugby - from each 22m line to halfway).
  const twentyTwoX = nearHome ? ZONE_X.home_22 : ZONE_X.away_22;
  const frac = 10 / 28;
  return ZONE_X.midfield + (twentyTwoX - ZONE_X.midfield) * frac;
}
// Maps "metres in from the nearest touchline" (0-35, half the real 70m
// width) to this SVG's Y space, anchored at the actual drawn touchline
// (`PITCH_PLAY_MARGIN` in from the true edge) rather than the old y=0 -
// shared by the hash marks below and, via the identical formula,
// `spatialLiveToViewY` (app_spatial_live.js) for the Spatial Engine's real
// agent/ball positions, so both stay consistent with each other and with
// where the touchline is actually drawn.
//
// `extraInset` (optional, defaults to 0 - every existing caller, including
// the hash marks/touchline-line-drawing below, gets byte-identical output)
// shrinks the usable band a little further than the drawn touchline itself.
// Bumping `PITCH_AD_BOARD_TOUCHLINE_GAP` alone (see that constant's own
// comment) only moved the drawn LINE in from the ad board - it didn't stop a
// real agent/ball position sitting exactly ON that line (a winger genuinely
// standing at the touchline, `y=0`/`FIELD_Y_MAX`) from mapping its marker's
// CENTER onto the line itself, so the marker's own radius still visibly
// poked past it either way (user screenshot, still reproduced after that
// gap bump: "hala sınırı aşıyorlar"). `spatialLiveToViewY` passes the
// marker's own radius here so a touchline-standing agent's marker EDGE (not
// its center) lands on the drawn line instead.
function pitchTouchlineY(metresFromNearTouchline, extraInset) {
  const margin = PITCH_PLAY_MARGIN + (extraInset || 0);
  return margin + (metresFromNearTouchline / 70) * (100 - 2 * margin);
}
function pitchHashMarksSvg() {
  // 5m/15m-from-touchline rows, mirrored on both sides (each `m` measured
  // in from its OWN nearest touchline, not a single running coordinate).
  const rows = [5, 15].flatMap(m => { const y = pitchTouchlineY(m); return [y, 100 - y]; });
  const xs = [
    ZONE_X.home_tryline, pitchLineX(5 / 22, true), ZONE_X.home_22, pitchTenMetreX(true),
    ZONE_X.midfield,
    pitchTenMetreX(false), ZONE_X.away_22, pitchLineX(5 / 22, false), ZONE_X.away_tryline,
  ];
  const ticks = [];
  for (const y of rows) {
    for (const x of xs) {
      ticks.push(`<line x1="${x - 1}" y1="${y}" x2="${x + 1}" y2="${y}" class="pitch-hashmark"/>`);
    }
  }
  return `<g>${ticks.join("")}</g>`;
}
// Stadium-style perimeter advertising boards along the top/bottom
// touchlines only (not the dead-ball lines behind the try-lines, per the
// user's own Football Manager reference) - thin tiled strips just inside
// the pitch edge, drawn before the line markings/hash marks/goalposts
// below so those stay crisply visible on top, and (at every call site)
// before the player-dots `<g>` is appended, so dots always paint over the
// boards.
//
// Revision: the first version cycled a fixed rotation of several
// competitions' logos on EVERY screen regardless of context (so a Hall of
// Fame Legends exhibition match showed Top 14/URC/Pro D2/... banners for no
// reason - user-reported). Now the board shows the ONE specific real
// tournament banner matching whatever match is actually being played,
// tiled/repeated across the strip - exact banner artwork the user supplied
// (hand-cropped into `PITCH_AD_BOARDS`, see `api_pitch_ad_boards`), not
// logo+text composited live. `competitionKey` is the SAME key
// `competitionCenterLogoSrc`/the scoreboard's center logo already resolves
// (Tournament/Season's own `league_key`, Classic Matches' `rwc_<year>`/
// `historical*` keys, etc.) - reusing `competitionLogoCodeForKey` here too
// means Tournament/Season mode gets fully correct per-league boards for
// free, with zero extra wiring beyond threading the same key one level
// further down into `pitchFrameSvg`.
//
// Modes with no inherent single competition (Friendly/Draft/Draft Cup
// between arbitrary squads, the Hall of Fame Legends/Dream Team exhibition,
// the Extras highlights-reel demo) have no real tournament to show - these
// pass a fixed, hand-picked key instead (`"hof"` for the Legends exhibition,
// since that screen IS specifically the Hall of Fame matchup) or omit the
// key entirely, falling back to `"international_test_matches"` - the one
// competition code this project already treats as its generic no-specific-
// competition catch-all (see `competition_logos.py`'s own docstring) - then
// to `"world_rugby"` if even that banner isn't cached, matching
// `competitionCenterLogoSrc`'s own fallback order.
function pitchAdBoardSrcForKey(competitionKey) {
  const boards = (typeof PITCH_AD_BOARDS !== "undefined" && PITCH_AD_BOARDS) || {};
  const code = competitionKey && (competitionLogoCodeForKey(competitionKey) || competitionKey);
  return (code && boards[code]) || boards.international_test_matches || boards.world_rugby || null;
}
let _pitchAdBoardPatternSeq = 0;
function pitchAdBoardStripSvg(y, competitionKey, flip) {
  const h = PITCH_AD_BOARD_HEIGHT;
  const src = pitchAdBoardSrcForKey(competitionKey);
  if (!src) return "";
  // Tile width picked to roughly match these banners' own real aspect ratio
  // (~13:1 to ~19:1 in the source sheets) at this strip's height, so a tile
  // boundary doesn't fall mid-logo too often - `xMidYMid slice` (cover-fit,
  // not stretch) on the tiled image absorbs the rest of the mismatch
  // without any distortion.
  const tileW = h * 15;
  const patId = `pitch-ad-pat-${_pitchAdBoardPatternSeq++}`;
  const patX = flip ? -(tileW / 2) : 0; // offsets top/bottom strips by half a tile so they don't look identically aligned
  return `
    <defs>
      <pattern id="${patId}" x="${patX}" y="${y}" width="${tileW}" height="${h}" patternUnits="userSpaceOnUse">
        <rect x="0" y="0" width="${tileW}" height="${h}" fill="#0d2a1a"/>
        <image href="${src}" x="0" y="0" width="${tileW}" height="${h}" preserveAspectRatio="xMidYMid slice"/>
      </pattern>
    </defs>
    <rect x="0" y="${y}" width="150" height="${h}" fill="url(#${patId})" class="pitch-ad-board"/>`;
}
// Ad boards sit flush at the true outer edge of the SVG ("en köşede
// kalmalı", user feedback on the first version of this feature, which
// instead moved the BOARDS inward and left the touchline implicit/
// invisible - no visible change resulted since the margin band was still
// plain pitch-field green on both sides of the invisible boundary). The
// gap this project actually wants is between the touchline (now drawn
// explicitly, see `pitchFrameSvg`'s `pitch-touchline` lines) and the ad
// board - achieved by moving the TOUCHLINE (and, for the Spatial Engine,
// every agent/ball position that can reach it - `spatialLiveToViewY` in
// app_spatial_live.js) inward by `PITCH_AD_BOARD_TOUCHLINE_GAP`, not by
// moving the board.
// Single source of truth for the player dot's own radius (`playerDotMarkup`'s
// main `<circle>`) - also used below to size the ad-board gap and (via
// `spatialLiveToViewY`'s own default `extraInset`) to keep a touchline-
// standing agent's marker fully on the green side of the drawn line. Was
// previously duplicated as a bare `2.2`/stale `1.5` literal in a few places,
// which is exactly how the ad-board gap went stale after the dot grew.
const PITCH_DOT_RADIUS = 2.2;
const PITCH_AD_BOARD_HEIGHT = 3.4;
// ~ one player marker's diameter - was left at the stale `r="1.5"`-era value
// of 3 after that radius grew (rating-badge/form-glyph/momentum additions
// needed a bigger dot to stay legible), so a winger standing right at the
// real touchline (`FIELD_Y_MAX`/`FIELD_Y_MIN`) had their marker's edge
// visibly poking past the drawn touchline line into the ad-board gap -
// user-reported ("RW'lerin bulduğu noktayı alttan uzatmalıyız... sınır
// dışında gözüküyorlar"). Bumping this alone only moves the drawn LINE, not
// where an agent's own marker CENTER gets mapped - see `pitchTouchlineY`'s
// `extraInset` for the other half of this fix.
const PITCH_AD_BOARD_TOUCHLINE_GAP = PITCH_DOT_RADIUS * 2;
// Distance from the true SVG edge (y=0/y=100) to the visible touchline -
// the band the ad board + its gap occupy. Shared with `spatialLiveToViewY`
// (app_spatial_live.js, loaded after this file) so the Spatial Engine's
// real touchline-to-touchline agent/ball positions render inside the
// touchline instead of underneath the ad board.
const PITCH_PLAY_MARGIN = PITCH_AD_BOARD_HEIGHT + PITCH_AD_BOARD_TOUCHLINE_GAP;
function pitchAdBoardsSvg(competitionKey) {
  return `${pitchAdBoardStripSvg(0, competitionKey, false)}` +
    `${pitchAdBoardStripSvg(100 - PITCH_AD_BOARD_HEIGHT, competitionKey, true)}`;
}
// The static field/lines, shared by every pitch diagram below - a 150x100
// viewBox (see the coordinate-system comment above `ZONE_X`).
function pitchFrameSvg(competitionKey) {
  const homeFive = pitchLineX(5 / 22, true), awayFive = pitchLineX(5 / 22, false);
  const homeTen = pitchTenMetreX(true), awayTen = pitchTenMetreX(false);
  return `
    <rect x="0" y="0" width="150" height="100" class="pitch-field"/>
    <rect x="0" y="0" width="${ZONE_X.home_tryline}" height="100" class="pitch-ingoal"/>
    <rect x="${ZONE_X.away_tryline}" y="0" width="${150 - ZONE_X.away_tryline}" height="100" class="pitch-ingoal"/>
    ${pitchAdBoardsSvg(competitionKey)}
    <line x1="0" y1="${PITCH_PLAY_MARGIN}" x2="150" y2="${PITCH_PLAY_MARGIN}" class="pitch-line pitch-touchline"/>
    <line x1="0" y1="${100 - PITCH_PLAY_MARGIN}" x2="150" y2="${100 - PITCH_PLAY_MARGIN}" class="pitch-line pitch-touchline"/>
    <line x1="0" y1="0" x2="0" y2="100" class="pitch-line pitch-deadball"/>
    <line x1="150" y1="0" x2="150" y2="100" class="pitch-line pitch-deadball"/>
    <line x1="${ZONE_X.home_tryline}" y1="0" x2="${ZONE_X.home_tryline}" y2="100" class="pitch-line pitch-tryline"/>
    <line x1="${ZONE_X.away_tryline}" y1="0" x2="${ZONE_X.away_tryline}" y2="100" class="pitch-line pitch-tryline"/>
    <line x1="${homeFive}" y1="0" x2="${homeFive}" y2="100" class="pitch-line pitch-fivemetre"/>
    <line x1="${awayFive}" y1="0" x2="${awayFive}" y2="100" class="pitch-line pitch-fivemetre"/>
    <line x1="${ZONE_X.home_22}" y1="0" x2="${ZONE_X.home_22}" y2="100" class="pitch-line"/>
    <line x1="${ZONE_X.away_22}" y1="0" x2="${ZONE_X.away_22}" y2="100" class="pitch-line"/>
    <line x1="${homeTen}" y1="0" x2="${homeTen}" y2="100" class="pitch-line pitch-tenmetre"/>
    <line x1="${awayTen}" y1="0" x2="${awayTen}" y2="100" class="pitch-line pitch-tenmetre"/>
    <line x1="${ZONE_X.midfield}" y1="0" x2="${ZONE_X.midfield}" y2="100" class="pitch-line pitch-halfway"/>
    ${pitchHashMarksSvg()}
    ${goalPostsSvg()}`;
}

// Plain luminance check (standard relative-luminance weights) to decide
// whether a dot's position label should be dark or light text - works for
// ANY real jersey color (some are very dark, e.g. New Zealand black; some
// are very light, e.g. England white), not just the two fallback colors.
function readableTextColor(hex) {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "");
  if (!m) return "#0a0f0d";
  const [r, g, b] = m.slice(1).map(h => parseInt(h, 16));
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.55 ? "#0a0f0d" : "#f5f5f5";
}

// One `<pattern>` SVG def approximating a real kit pattern type (see
// `data/sources/club_kit_patterns.py`'s own docstring for the full
// vocabulary/rationale) - `baseColor` is the team's existing solid
// `TEAM_COLORS`/`CLUB_COLORS` value (unchanged, still the dominant fill),
// `colors` is that pattern's own accent color(s) layered on top. Tuned for
// the small, fixed jersey-icon scale these dots render at (r=2.2 view
// units) - stripes/checks use a tiling `<pattern>`, halves/quarters/bands
// use a single `objectBoundingBox` shape, so each still reads clearly at
// that size rather than aliasing into mush. `duz` never reaches this
// function (callers skip straight to the plain solid fill).
function kitPatternSvgDef(id, baseColor, type, colors) {
  const c1 = colors[0] || "#ffffff";
  const c2 = colors[1] || c1;
  const c3 = colors[2] || c1;
  const c4 = colors[3] || c2;
  const d = 4.4; // dot diameter in pitch-view units (r=2.2)
  switch (type) {
    case "yatay_cizgi":
      return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${d}" height="${d / 4}">
        <rect width="${d}" height="${d / 4}" fill="${baseColor}"/>
        <rect width="${d}" height="${d / 8}" fill="${c1}"/>
      </pattern>`;
    case "dikey_cizgi":
      return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${d / 4}" height="${d}">
        <rect width="${d / 4}" height="${d}" fill="${baseColor}"/>
        <rect width="${d / 8}" height="${d}" fill="${c1}"/>
      </pattern>`;
    case "kareli":
      return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${d / 2}" height="${d / 2}">
        <rect width="${d / 2}" height="${d / 2}" fill="${baseColor}"/>
        <rect width="${d / 4}" height="${d / 4}" fill="${c1}"/>
        <rect x="${d / 4}" y="${d / 4}" width="${d / 4}" height="${d / 4}" fill="${c1}"/>
      </pattern>`;
    case "yarim":
      return `<pattern id="${id}" patternUnits="objectBoundingBox" width="1" height="1">
        <rect width="0.5" height="1" fill="${baseColor}"/>
        <rect x="0.5" width="0.5" height="1" fill="${c1}"/>
      </pattern>`;
    case "ceyrek":
      return `<pattern id="${id}" patternUnits="objectBoundingBox" width="1" height="1">
        <rect width="0.5" height="0.5" fill="${baseColor}"/>
        <rect x="0.5" width="0.5" height="0.5" fill="${c1}"/>
        <rect y="0.5" width="0.5" height="0.5" fill="${c2}"/>
        <rect x="0.5" y="0.5" width="0.5" height="0.5" fill="${c4 !== c2 ? c4 : c3}"/>
      </pattern>`;
    case "v_yaka_bant":
      return `<pattern id="${id}" patternUnits="objectBoundingBox" width="1" height="1">
        <rect width="1" height="1" fill="${baseColor}"/>
        <polygon points="0.5,0 0.15,0.4 0.85,0.4" fill="${c1}"/>
      </pattern>`;
    case "capraz_bant":
      return `<pattern id="${id}" patternUnits="objectBoundingBox" width="1" height="1" patternTransform="rotate(45)">
        <rect width="1" height="1" fill="${baseColor}"/>
        <rect y="0.35" width="1" height="0.3" fill="${c1}"/>
      </pattern>`;
    case "yan_panel":
      return `<pattern id="${id}" patternUnits="objectBoundingBox" width="1" height="1">
        <rect width="1" height="1" fill="${baseColor}"/>
        <rect width="0.3" height="1" fill="${c1}"/>
      </pattern>`;
    case "desenli":
      // Best-effort abstraction, not a literal motif (see module docstring) -
      // a loose accent-colored dot scatter, distinguishable from plain `duz`
      // without pretending to reproduce a real tribal/national design.
      return `<pattern id="${id}" patternUnits="userSpaceOnUse" width="${d / 3}" height="${d / 3}">
        <rect width="${d / 3}" height="${d / 3}" fill="${baseColor}"/>
        <circle cx="${d / 6}" cy="${d / 6}" r="${d / 10}" fill="${c1}" opacity="0.85"/>
      </pattern>`;
    default:
      return "";
  }
}

// CSS-background twin of `kitPatternSvgDef` above, for the Old Engine's own
// `.live-pitch-marker`/`.live-bench-chip` cards (plain HTML divs, not SVG,
// so an SVG `<pattern>` fill isn't usable there) - same pattern-type
// vocabulary/rationale (`club_kit_patterns.py`'s docstring), same
// `baseColor`-stays-dominant/`colors`-are-accents convention, just
// approximated with CSS gradients instead of SVG shapes since this renders
// at an even smaller (badge-sized) scale. `duz` (and anything with no
// resolved base color at all) returns a plain solid-color background,
// unchanged from how a swatch would have looked before patterns existed.
function jerseyCssBackground(baseColor, type, colors) {
  if (!baseColor) return "";
  const c1 = (colors && colors[0]) || "#ffffff";
  const c2 = (colors && colors[1]) || c1;
  const c4 = (colors && colors[3]) || c2;
  switch (type) {
    case "yatay_cizgi":
      return `background:repeating-linear-gradient(0deg, ${baseColor} 0px, ${baseColor} 3px, ${c1} 3px, ${c1} 6px)`;
    case "dikey_cizgi":
      return `background:repeating-linear-gradient(90deg, ${baseColor} 0px, ${baseColor} 3px, ${c1} 3px, ${c1} 6px)`;
    case "kareli":
      // Classic two-offset-layer CSS checkerboard trick.
      return `background-color:${baseColor}; background-image:` +
        `linear-gradient(45deg, ${c1} 25%, transparent 25%, transparent 75%, ${c1} 75%),` +
        `linear-gradient(45deg, ${c1} 25%, transparent 25%, transparent 75%, ${c1} 75%);` +
        `background-size:6px 6px; background-position:0 0, 3px 3px`;
    case "yarim":
      return `background:linear-gradient(90deg, ${baseColor} 50%, ${c1} 50%)`;
    case "ceyrek":
      // Four pie quadrants, same 4-color idea as the SVG version's four
      // rects - exact corner mapping doesn't need to match, just "quarters".
      return `background:conic-gradient(${baseColor} 0deg 90deg, ${c1} 90deg 180deg, ${c4} 180deg 270deg, ${c2} 270deg 360deg)`;
    case "v_yaka_bant":
      // A thin accent-colored band near the top, standing in for a collar.
      return `background-color:${baseColor}; background-image:` +
        `linear-gradient(to bottom, ${c1} 0%, ${c1} 22%, transparent 22%)`;
    case "capraz_bant":
      return `background-color:${baseColor}; background-image:` +
        `linear-gradient(45deg, transparent 40%, ${c1} 40%, ${c1} 60%, transparent 60%)`;
    case "yan_panel":
      return `background:linear-gradient(90deg, ${c1} 0%, ${c1} 30%, ${baseColor} 30%, ${baseColor} 100%)`;
    case "desenli":
      // Best-effort abstraction, not a literal motif (see `kitPatternSvgDef`'s
      // own `desenli` comment and `club_kit_patterns.py`'s docstring) - a
      // loose accent-colored fleck scatter, distinguishable from plain `duz`.
      return `background-color:${baseColor}; background-image:` +
        `radial-gradient(circle at 30% 30%, ${c1} 18%, transparent 19%),` +
        `radial-gradient(circle at 70% 65%, ${c1} 18%, transparent 19%)`;
    case "duz":
    default:
      return `background:${baseColor}`;
  }
}

// Small jersey color/pattern swatch for a `.live-pitch-marker`/`.live-bench-chip`
// - `side` is "home"/"away", `colors` is a `resolveTeamColors(...)` result
// (or null/undefined if colors never resolved, e.g. an unrecognized team
// name - same "nothing honest to show" fallback every other color-driven
// badge in this app already uses). Returns "" (no swatch at all) rather
// than guessing when there's no real color to show.
function jerseySwatchHtml(side, colors) {
  if (!colors) return "";
  const color = side === "home" ? colors.home : colors.away;
  if (!color) return "";
  const pattern = side === "home" ? colors.homePattern : colors.awayPattern;
  const bg = jerseyCssBackground(color, pattern && pattern.type, pattern && pattern.colors);
  return `<div class="live-pitch-marker-jersey" style="${bg}"></div>`;
}

// One fixed id per side ("kit-pattern-home"/"kit-pattern-away") - safe
// because only one pitch SVG with populated player dots is ever in the DOM
// at a time (the pre-match/live Spatial Engine screens swap the same mount
// point; the Old Engine's own zone-based live pitch never populates its
// dots group with real colors - see `pitchSvgHtml`'s own call sites). Emits
// nothing for `duz`/unknown-pattern/unresolved-color sides - `playerDotMarkup`
// falls back to its existing plain solid fill for those exactly as before.
function kitPatternDefsSvg(colors) {
  if (!colors) return "";
  let defs = "";
  if (colors.home && colors.homePattern && colors.homePattern.type && colors.homePattern.type !== "duz") {
    defs += kitPatternSvgDef("kit-pattern-home", colors.home, colors.homePattern.type, colors.homePattern.colors || []);
  }
  if (colors.away && colors.awayPattern && colors.awayPattern.type && colors.awayPattern.type !== "duz") {
    defs += kitPatternSvgDef("kit-pattern-away", colors.away, colors.awayPattern.type, colors.awayPattern.colors || []);
  }
  return defs ? `<defs>${defs}</defs>` : "";
}

// Markup for one player dot - colored by the REAL team's own jersey color
// when it's a known real union (`colors.home`/`colors.away`, from
// `data/sources/team_colors.py` via `/api/logos`), falling back to the
// generic high-contrast home/away colors (style.css's `.pitch-dot-home`/
// `-away`) for a custom/mixed-pool/Legends team that has no single real
// jersey to look up - 2-letter position label, text color auto-picked for
// readability against whatever the actual fill color turns out to be.
// `p.highlightColor` is optional - an extra colored ring drawn around the
// dot (e.g. gold for a try-celebrating agent, orange for one mid-walk-off/
// walk-on during a substitution). Omitted by every caller that doesn't pass
// it, so existing callers render byte-identical to before this was added.
// `p.condition`/`p.formLevel` (both optional - every existing caller omits
// them and gets byte-identical output to before): parity extras for the
// Spatial Engine's live pitch view (`renderSpatialControlledMatch`), which
// has no HTML-overlay marker like the Old Engine's `liveTeamPitchHtml` to
// carry a name/form-arrow/condition-ring - these continuously-moving dots
// are drawn as raw SVG, so the SAME information the Old Engine's marker
// shows is rendered here as SVG primitives instead (a name label, a
// form-arrow glyph using the same up/green-#2ecc71 vs. down/red-#e0503a
// colors as `formArrowHtml`, and a condition-warning ring using the same
// <40/<60 thresholds as `conditionWarningClass`) rather than reusing the
// HTML marker verbatim, which an SVG `<g>` can't host directly.
function playerDotMarkup(p, colors) {
  const color = p.isHome ? colors?.home : colors?.away;
  const pattern = p.isHome ? colors?.homePattern : colors?.awayPattern;
  const patternId = p.isHome ? "kit-pattern-home" : "kit-pattern-away";
  // A plain `fill="url(#...)"` attribute is safe here (unlike a plain
  // `fill="${color}"` attribute would have been, see the rating-badge
  // comment below) because it's only ever used when `color` resolved, which
  // means `fallbackClass` is empty - no `.pitch-dot-home circle`/`-away
  // circle` class-based rule exists to out-rank it.
  const usePattern = !!(color && pattern && pattern.type && pattern.type !== "duz");
  const fillStyle = usePattern ? ` fill="url(#${patternId})"` : (color ? ` style="fill:${color}"` : "");
  const fallbackClass = color ? "" : (p.isHome ? " pitch-dot-home" : " pitch-dot-away");
  const highlightRing = p.highlightColor
    ? `<circle r="2.8" fill="none" stroke="${p.highlightColor}" stroke-width="0.6"/>` : "";
  let conditionRing = "";
  if (p.condition !== undefined && p.condition !== null && !p.highlightColor) {
    if (p.condition < 40) conditionRing = `<circle r="2.6" fill="none" stroke="#e05030" stroke-width="0.4"/>`;
    else if (p.condition < 60) conditionRing = `<circle r="2.6" fill="none" stroke="#e0a030" stroke-width="0.4"/>`;
  }
  const nameLabel = p.name
    ? `<text y="3.6" text-anchor="middle" class="pitch-dot-name">${p.name}</text>` : "";
  // Pre-match-only extra: "fit X.X - cond NN", matching the Old Engine's own
  // `liveTeamPitchHtml` statLine text - only passed by the pre-match caller
  // (`spatialDotsMarkup(..., {preMatch: true})`), so the already-crowded live
  // view gains no new text (would only make the Phase 1-disclosed crowding
  // problem worse there).
  const statLine = p.fit !== undefined && p.fit !== null
    ? `<text y="5.0" text-anchor="middle" class="pitch-dot-stat">fit ${p.fit.toFixed(1)} &middot; cond ${(p.condition ?? 100).toFixed(0)}</text>` : "";
  // SVG-compatible twin of `ratingBadgeHtml` (which is `position:absolute`,
  // not usable inside an SVG `<g>`) - same `matchRating10`/`sofascoreRatingColor`
  // scale/tiering, rendered as a small filled circle + number instead of a div.
  let ratingBadge = "";
  if (p.rating !== undefined && p.rating !== null) {
    const r = matchRating10(p.rating);
    // Same CSS-outranks-presentation-attribute trap as the form arrow below:
    // `.pitch-dot-home circle`/`.pitch-dot-away circle` (style.css) matches
    // ANY circle inside the dot group, including this badge's, so a plain
    // `fill="..."` attribute silently lost to the team color whenever the
    // main dot falls back to those classes (unresolved team color). Using
    // `style="fill:...""` instead wins over class-based rules, same as the
    // main dot's own `fillStyle`.
    ratingBadge = `<g transform="translate(2.0,-2.2)"><circle r="1.5" style="fill:${sofascoreRatingColor(r)}"/>` +
      `<text y="0.5" text-anchor="middle" class="pitch-dot-rating">${r.toFixed(1)}</text></g>`;
  }
  // Color was previously set via an inline SVG `fill="..."` presentation
  // attribute, which CSS always outranks - the general `.pitch-dot text {
  // fill: #0a0f0d }` rule was silently winning over it, so every arrow
  // rendered dark/black regardless of direction (the user's reported "oklar
  // siyah olunca birbirine giriyor" bug) instead of the intended green/red.
  // Fixed by using the SAME `form-up`/`form-down` classes (and the SAME
  // #2ecc71/#e0503a colors) `formArrowHtml` already uses for the Old Engine's
  // own marker, given real CSS specificity below instead of a losing
  // presentation attribute.
  let formGlyph = "";
  if (p.formLevel) {
    const up = p.formLevel > 0;
    const arrow = up ? "\u25B2" : "\u25BC";
    const cls = up ? "form-up" : "form-down";
    formGlyph = `<text y="-2.6" text-anchor="middle" class="pitch-dot-form ${cls}">${Math.abs(p.formLevel) >= 2 ? arrow + arrow : arrow}</text>`;
  }
  // SVG-compatible twin of the pitch-marker momentum smiley above (see
  // `momentumSmileyHtml`) - same tiers/faces, rendered as SVG text instead
  // of an absolutely-positioned div (not usable inside an SVG `<g>`).
  // `p.momentumShowNeutral` (pre-match only, see `spatialDotsMarkup`) shows
  // the neutral face even at a level-0 roll, mirroring how form arrows are
  // already visible pre-match - momentum is now rolled once at kickoff (same
  // as form), so it's usually already non-zero, but without this flag a
  // level-0 roll specifically would render nothing. Moved to top-left (was stacked directly under
  // the dot at the same y as the name label, overlapping it) to mirror the
  // rating badge's top-right placement instead.
  let momentumGlyph = "";
  const momentumLevel = p.momentumLevel ?? 0;
  if (momentumLevel || p.momentumShowNeutral) {
    const face = MOMENTUM_FACES[String(momentumLevel)];
    if (face) {
      momentumGlyph = `<g transform="translate(-2.0,-2.2)"><text y="0.5" text-anchor="middle" class="pitch-dot-momentum">${face}</text></g>`;
    }
  }
  // Forwards cluster tightly at kickoff/breakdowns, where several name
  // labels can visually overlap - a hover tooltip (native browser title,
  // no extra markup/JS needed) keeps every player's full info reachable
  // even when the on-screen label itself is crowded out.
  // Live-match dots (Spatial Engine) now carry only `position`/`rating` -
  // the name/condition tooltip above still makes sense for pre-match dots,
  // but a live dot with no name shouldn't lose its hover tooltip entirely,
  // so it falls back to "position - rating X.X" instead.
  const title = p.name
    ? `<title>${p.name} (${p.position})${p.condition !== undefined ? ` - condition ${p.condition.toFixed(0)}` : ""}</title>`
    : (p.rating !== undefined && p.rating !== null
      ? `<title>${p.position} - rating ${matchRating10(p.rating).toFixed(1)}</title>` : "");
  return `
    <g class="pitch-dot${fallbackClass}" transform="translate(${p.x},${p.y})">
      ${title}
      ${conditionRing}
      ${highlightRing}
      <circle r="${PITCH_DOT_RADIUS}"${fillStyle}/>
      <text y="0.8" style="fill:${readableTextColor(color)}">${POSITION_ABBREV[p.position] || ""}</text>
      ${formGlyph}
      ${momentumGlyph}
      ${ratingBadge}
      ${nameLabel}
      ${statLine}
    </g>`;
}

// The ball itself - a small, neutral marker distinct from either team's
// color, at the exact zone/side anchor point every player offset above is
// built from.
// A stylized rugby ball matching the classic white Gilbert look - white
// body, bold black outline, and two curved seam lines bowing toward each
// other from tip to tip (forming the lens/eye shape where they cross
// mid-ball), not a single straight lace line like an American football.
// Rounder/fatter proportions than a football too (roughly 1.6:1
// length:width), not the elongated, pointy-tipped shape earlier versions
// of this marker accidentally read as.
function ballDotMarkup(ball, extraClass) {
  const cls = extraClass ? ` ${extraClass}` : "";
  return `<g class="pitch-ball${cls}" transform="translate(${ball.x},${ball.y})">
    <ellipse rx="1.5" ry="0.95"/>
    <path d="M -1.4,0 Q 0,-0.55 1.4,0" class="pitch-ball-seam"/>
    <path d="M -1.4,0 Q 0,0.55 1.4,0" class="pitch-ball-seam"/>
  </g>`;
}

// Team of the Tournament/Season (`report.team_of_tournament`/
// `state.team_of_season`) - a real, if stylized, "team sheet" shape on the
// SAME pitch coordinate system every other diagram here uses, NOT a
// simulated in-play moment (no zone/side/tactics to derive one from - this
// is an all-star XV assembled from up to 15 different real teams, not one
// team's own live match), so it gets its own simple, fixed layout instead
// of reusing `computePlayerPositions`'s event-driven formation logic. Each
// player's marker is their OWN real team's crest (the user's own request:
// use team logos as the point marker), not a generic colored dot - since a
// different slot can come from a different real team entirely.
// Spacing here (new) is deliberately much wider than a real packed scrum
// diagram - this is an interactive card layout (each position is a whole
// readable name+rating+stat box, not a tiny dot), so adjacent positions
// need enough room apart that their boxes don't overlap on a typically-
// sized panel (user-reported: Loosehead/Lock(4)/Hooker boxes were stacked
// almost on top of each other at only 4-8 units apart).
const TEAM_SHEET_FORMATION = {
  "Loosehead Prop": {x: 13, y: 18}, "Hooker": {x: 7, y: 50}, "Tighthead Prop": {x: 13, y: 82},
  "Lock (4)": {x: 26, y: 32}, "Lock (5)": {x: 26, y: 68},
  "Blindside Flanker": {x: 38, y: 14}, "Openside Flanker": {x: 38, y: 86}, "Number 8": {x: 34, y: 50},
  "Scrum-half": {x: 54, y: 50}, "Fly-half": {x: 75, y: 50},
  "Left Wing": {x: 94, y: 7}, "Inside Centre": {x: 78, y: 28}, "Outside Centre": {x: 85, y: 72}, "Right Wing": {x: 94, y: 93},
  "Fullback": {x: 100, y: 50},
};

function teamOfTournamentPitchHtml(rows, idPrefix) {
  const markers = (rows || []).map(row => {
    const pos = TEAM_SHEET_FORMATION[row.position] || {x: 50, y: 50};
    const code = logoCodeFor(row.team);
    const logoSrc = code ? LOGOS[code] : null;
    const marker = logoSrc
      ? `<image href="${logoSrc}" x="${pos.x - 4.5}" y="${pos.y - 4.5}" width="9" height="9" preserveAspectRatio="xMidYMid meet"/>`
      : `<circle cx="${pos.x}" cy="${pos.y}" r="3.2" class="pitch-dot-home" />`;
    return `<g class="team-of-tournament-marker">${marker}
      <text x="${pos.x}" y="${pos.y + 8.5}">${row.name}</text></g>`;
  }).join("");
  return `
    <svg class="pitch-svg" id="${idPrefix}-svg" viewBox="0 0 150 100">
      ${pitchFrameSvg()}
      ${markers}
    </svg>`;
}

function pitchSvgHtml(id, competitionKey, colors) {
  return `<svg class="pitch-svg" id="${id}" viewBox="0 0 150 100">
    ${pitchFrameSvg(competitionKey)}
    ${kitPatternDefsSvg(colors)}
    <g id="${id}-dots"></g>
  </svg>`;
}

// The end-of-match "average positions" heatmap panel (used to live here)
// was removed per user feedback - it wasn't showing much useful
// information in practice. The live pitch diagram (`pitchSvgHtml`/
// `updatePitchSvg`, shown while a match is actually being watched) is
// unaffected - this only removed the after-the-fact averaged snapshot.

// A kick's ball marker previously snapped straight to its final resting
// spot the instant the event was revealed (the dashed trajectory line was
// drawn, but the ball itself never visibly traveled it) - this is what the
// user saw as "the ball teleports" on a conversion/penalty attempt. Fixed
// below by animating the ball marker itself, frame by frame, along the
// real trajectory - a quadratic Bezier through the SAME arc apex
// `kickTrajectoryMarkup`'s own dashed-line curve already uses, so the ball
// visibly follows the drawn path rather than ignoring it. Tracked per
// dots-group element so a later repaint (a new event, or skip-to-end)
// cleanly cancels any still-running kick animation instead of stacking
// two at once.
const PITCH_KICK_ANIMATIONS = new Map();
function quadBezierPoint(t, p0, p1, p2) {
  const mt = 1 - t;
  return mt * mt * p0 + 2 * mt * t * p1 + t * t * p2;
}
function animatePitchKickBall(dotsGroup, ballEl, kick, end, durationMs) {
  const midX = (kick.x + end.x) / 2;
  const midY = (kick.y + end.y) / 2 - 6;
  const start = (typeof performance !== "undefined" ? performance.now() : Date.now());
  function step(now) {
    const t = Math.min(1, (now - start) / durationMs);
    const x = quadBezierPoint(t, kick.x, midX, end.x);
    const y = quadBezierPoint(t, kick.y, midY, end.y);
    if (!ballEl.isConnected) { PITCH_KICK_ANIMATIONS.delete(dotsGroup); return; }
    ballEl.setAttribute("transform", `translate(${x},${y})`);
    if (t < 1) {
      PITCH_KICK_ANIMATIONS.set(dotsGroup, requestAnimationFrame(step));
    } else {
      PITCH_KICK_ANIMATIONS.delete(dotsGroup);
    }
  }
  PITCH_KICK_ANIMATIONS.set(dotsGroup, requestAnimationFrame(step));
}

// Superseded by `updatePitchSvgRich` below (every mode's live-match pitch
// now uses the same real multi-keyframe sequence animation the
// experimental "Animation test" screen built - see that function's own
// comment) - kept, unused, only as a plain reference for the single-snap
// shape this replaced; not called from anywhere anymore.
function updatePitchSvg(eventsEl, events, cursor, lineups) {
  if (!eventsEl || !eventsEl.id || !lineups) return;
  const dotsGroup = document.getElementById(`${eventsEl.id.replace(/-events$/, "-pitch")}-dots`);
  if (!dotsGroup) return;
  const runningKick = PITCH_KICK_ANIMATIONS.get(dotsGroup);
  if (runningKick) { cancelAnimationFrame(runningKick); PITCH_KICK_ANIMATIONS.delete(dotsGroup); }
  if (cursor <= 0 || !events.length) return;
  const e = events[Math.min(cursor, events.length) - 1];
  if (!e.zone || !e.side) return;
  const positions = computePlayerPositions(e, lineups.homeName, lineups.awayName, lineups.home, lineups.away);
  let ball = ballPosition(e.zone, e.side);
  const colors = resolveTeamColors(lineups.homeName, lineups.awayName);
  let kickHtml = "";
  let animTraj = null;
  const kickInfo = kickAttemptInfo(e);
  if (kickInfo) {
    const traj = kickTrajectory(e, kickInfo, lineups.homeName);
    ball = traj.kick; // the ball starts this paint at the real kicker's own spot, not the resting point
    kickHtml = kickTrajectoryMarkup(traj, kickInfo.success);
    animTraj = traj;
  }
  dotsGroup.innerHTML = positions.map(p => playerDotMarkup(p, colors)).join("") + kickHtml + ballDotMarkup(ball, "pitch-ball-anim");
  if (animTraj) {
    const ballEl = dotsGroup.querySelector(".pitch-ball-anim");
    if (ballEl) animatePitchKickBall(dotsGroup, ballEl, animTraj.kick, animTraj.end, 650);
  }
}

// Brings the experimental "Animation test" screen's own proven dynamic
// system (real multi-keyframe try/penalty/lineout/scrum sequences, real
// per-phase passing/defense movement, per-player speed variance/idle
// wobble, smooth kick-ball travel) into the MAIN app's shared live-match
// pitch (`renderLiveMatchState`, used by every regular mode - Friendly,
// Draft, Tournament, Season, Classic Matches) - the user's own explicit
// request once that screen was judged "ready" ("Bence artık baya hazır
// oldu bura test yeri olarak kalsın. Biz bütün modlara bu dinamik hareketi
// entegre edelim"). The experimental screen's own sequence/formation engine
// (`experimentalSequenceKind`/`experimentalBuildFrames`/`experimentalPaint`/
// `computeExperimentalPlayerPositions`, etc.) was already written as pure
// functions over a plain `{homeName, awayName, homeLineup, awayLineup}`-
// shaped state object, not tied to that screen's own globals - so this
// reuses those exact functions directly rather than forking a second copy
// to keep in sync. Only a thin, main-app-specific adapter is new here:
// persistent per-pitch state (keyed by the dots-group element, mirroring
// `PITCH_KICK_ANIMATIONS`'s own existing keying convention) driving a
// continuous requestAnimationFrame loop, and a normal-tick-vs-skip
// distinction `pacedEventReveal`'s own cursor already implies (a single
// event advancing by exactly one plays the real animated sequence; a
// multi-event jump - "Skip to end", "Skip to next substitution", or simply
// re-rendering a live match that's already partway through - snaps
// straight to the real final position instead of replaying N sequences
// instantly, matching the OLD system's own always-instant "skip" feel).
const PITCH_RICH_ANIM_STATES = new Map();

// A single real event, played as a real animated sequence (normal,
// one-event-at-a-time tick) - identical in spirit to
// `experimentalApplyEvent`, minus that screen's own event-text DOM update.
function pitchApplyEvent(state, e) {
  if (!e.zone || !e.side) return;
  const kind = experimentalSequenceKind(e);
  const frames = experimentalBuildFrames(kind, e, state);
  experimentalScheduleSequence(state, frames);
  if (kind === "kick") {
    const info = kickAttemptInfo(e);
    const traj = kickTrajectory(e, info, state.homeName);
    state.extraMarkup = kickTrajectoryMarkup(traj, info.success);
  } else {
    state.extraMarkup = "";
  }
}

// A multi-event jump ("Skip to end"/"Skip to next substitution", or the
// already-watched portion of a live match being re-rendered from scratch) -
// instant placement at the real final position, same as the old system's
// own always-instant behavior, never an N-sequence replay.
function pitchSnapToEvent(state, e) {
  if (!e.zone || !e.side) { state.targets = {}; state.extraMarkup = ""; return; }
  const positions = computeExperimentalPlayerPositions(e, state.homeName, state.awayName, state.homeLineup, state.awayLineup);
  state.targets = experimentalMapFromPositions(positions);
  const kickInfo = kickAttemptInfo(e);
  if (kickInfo) {
    const traj = kickTrajectory(e, kickInfo, state.homeName);
    state.targets.ball = traj.end;
    state.extraMarkup = kickTrajectoryMarkup(traj, kickInfo.success);
  } else {
    state.targets.ball = ballPosition(e.zone, e.side);
    state.extraMarkup = "";
  }
  state.current = {};
  for (const key of Object.keys(state.targets)) state.current[key] = {x: state.targets[key].x, y: state.targets[key].y};
}

// A carded player is never replaced on the pitch (a red card leaves the
// team on 14 for the rest of the match; a yellow leaves it on 14 for the
// real 10-minute sin-bin - same duration `_issue_card`/`_active_card_types`
// use server-side) - so the 2D pitch dots should actually show 14, not
// keep drawing all 15 the whole match (user-reported: "kırmızı veya sarı
// gören oyuncu 2d kısımda gözükmüyor" - raised as a question about whether
// this was modeled; it wasn't, now it is). Matches a card event's text
// (`"{name} ({team}) is shown a {red|yellow|second yellow} card."`, see
// `_issue_card` in match_engine.py) back to a POSITION via the lineup's own
// name->position map, since dots are keyed by position, not player identity.
const CARD_EVENT_RE = /^(.*?) \([^)]*\) is shown a (.*) card\.$/;
function computeCardedOffKeys(events, cursor, lineups) {
  const off = new Set();
  const shown = events.slice(0, Math.min(cursor, events.length));
  if (!shown.length) return off;
  const minute = shown[shown.length - 1].minute;
  const nameToPosition = (lineup) => {
    const m = {};
    for (const slot of lineup) m[slot.name] = slot.position;
    return m;
  };
  const homeByName = nameToPosition(lineups.home);
  const awayByName = nameToPosition(lineups.away);
  for (const e of shown) {
    const m = CARD_EVENT_RE.exec(e.text || "");
    if (!m) continue;
    const isRed = /red/i.test(m[2]);
    if (!isRed && minute - e.minute >= 10) continue; // yellow's sin-bin time has already elapsed
    const isHome = e.team === lineups.homeName;
    const position = (isHome ? homeByName : awayByName)[m[1]];
    if (position) off.add(experimentalDotKey(isHome, position));
  }
  return off;
}

function updatePitchSvgRich(eventsEl, events, cursor, lineups) {
  if (!eventsEl || !eventsEl.id || !lineups) return;
  const dotsGroup = document.getElementById(`${eventsEl.id.replace(/-events$/, "-pitch")}-dots`);
  if (!dotsGroup) return;
  // A stale kick-only animation from the now-superseded `updatePitchSvg`
  // should never still be running on this element - harmless no-op once
  // nothing calls that function anymore, kept as a defensive safety net.
  const runningKick = PITCH_KICK_ANIMATIONS.get(dotsGroup);
  if (runningKick) { cancelAnimationFrame(runningKick); PITCH_KICK_ANIMATIONS.delete(dotsGroup); }

  let entry = PITCH_RICH_ANIM_STATES.get(dotsGroup);
  const sameMatch = entry && entry.homeName === lineups.homeName && entry.awayName === lineups.awayName;
  if (!entry || !sameMatch) {
    if (entry) { cancelAnimationFrame(entry.rafId); for (const t of entry.state.sequenceTimers || []) clearTimeout(t); }
    const colors = resolveTeamColors(lineups.homeName, lineups.awayName);
    const state = {
      homeName: lineups.homeName, awayName: lineups.awayName,
      homeLineup: lineups.home, awayLineup: lineups.away,
      dots: [
        ...lineups.home.map(slot => ({isHome: true, position: slot.position, name: slot.name})),
        ...lineups.away.map(slot => ({isHome: false, position: slot.position, name: slot.name})),
      ],
      current: {}, targets: {}, speedFactors: {}, sequenceTimers: [], extraMarkup: "",
    };
    entry = {state, rafId: null, homeName: lineups.homeName, awayName: lineups.awayName, lastCursor: 0};
    PITCH_RICH_ANIM_STATES.set(dotsGroup, entry);
    const loop = () => {
      if (!dotsGroup.isConnected) {
        PITCH_RICH_ANIM_STATES.delete(dotsGroup);
        return;
      }
      experimentalPaint(entry.state, dotsGroup, colors);
      entry.rafId = requestAnimationFrame(loop);
    };
    entry.rafId = requestAnimationFrame(loop);
  }

  entry.state.offKeys = computeCardedOffKeys(events, cursor, lineups);
  if (cursor <= 0 || !events.length) { entry.state.targets = {}; entry.lastCursor = 0; return; }
  const e = events[Math.min(cursor, events.length) - 1];
  if (!e.zone || !e.side) return;
  const delta = cursor - entry.lastCursor;
  if (delta === 1) {
    pitchApplyEvent(entry.state, e);
  } else {
    pitchSnapToEvent(entry.state, e);
  }
  entry.lastCursor = cursor;
}

// Rebuilds a "Home X - Y Away" scoreline string (the exact format
// `MatchResult.scoreline()` produces server-side) with a different score
// substituted in, by locating the FINAL score's "X - Y" substring and
// swapping it for the in-progress one - avoids needing the home/away team
// names as separate fields when only the finished scoreline string is on
// hand (e.g. `renderReport`'s `data.scoreline`).
function scorelineWithScore(fullScoreline, finalHome, finalAway, curHome, curAway) {
  const finalPattern = `${finalHome} - ${finalAway}`;
  const idx = fullScoreline.indexOf(finalPattern);
  if (idx === -1) return fullScoreline;
  return fullScoreline.slice(0, idx) + `${curHome} - ${curAway}` + fullScoreline.slice(idx + finalPattern.length);
}

/**
 * Drives paced reveal of `events` (starting from `startAt`, so a live
 * match's already-shown events aren't re-revealed) into `eventsEl`.
 * Returns {skipToEnd, skipToNextEvent, setDelay, isDone} for a caller's
 * control buttons to use.
 */
// `onComplete` fires once the reveal cursor first reaches the end of the
// events list - by natural playback, "Skip to end", or "Skip to next
// substitution" happening to land on the last event - whichever happens
// first. This is what lets a caller hide the final score/Player of the
// Match/box score until the viewer has actually watched (or explicitly
// skipped) their way to full time, instead of spoiling the result the
// instant the report loads.
// `homeAdvantageFor`: the match's `home_advantage_for` (the genuine home
// team's name, or null/undefined at a neutral venue - see
// `shouldPlayCheer`) - only consulted during natural tick-by-tick
// playback, never on "skip to next substitution"/"skip to end" (which can
// jump over, or instantly reveal, many events at once - playing a cheer
// per skipped-over score would spam N sounds simultaneously).
function pacedEventReveal(eventsEl, events, startAt, delayMs, onComplete, onScoreUpdate, homeAdvantageFor, pitchLineups) {
  let cursor = startAt || 0;
  let delay = delayMs || 650;
  let timer = null;
  let completed = false;

  function paint() {
    eventsEl.innerHTML = events.slice(0, cursor).map(formatEventLine).join("");
    eventsEl.scrollTop = eventsEl.scrollHeight;
    if (onScoreUpdate) {
      const s = scoreAtCursor(events, cursor);
      onScoreUpdate(s.home, s.away, cursor);
    }
    updateZoneBar(eventsEl, events, cursor);
    updatePitchSvgRich(eventsEl, events, cursor, pitchLineups);
  }
  function stop() {
    if (timer) { clearInterval(timer); timer = null; }
  }
  function checkComplete() {
    if (!completed && cursor >= events.length) {
      completed = true;
      if (onComplete) onComplete();
    }
  }
  function tick() {
    if (cursor >= events.length) { stop(); return; }
    cursor++;
    if (shouldPlayCheer(events[cursor - 1], homeAdvantageFor)) playCheerSound();
    paint();
    if (cursor >= events.length) stop();
    checkComplete();
  }
  function start() {
    stop();
    if (cursor < events.length) timer = setInterval(tick, delay);
  }

  paint();
  checkComplete();
  start();

  return {
    skipToEnd() { cursor = events.length; paint(); stop(); checkComplete(); },
    skipToNextEvent() {
      let idx = -1;
      for (let i = cursor; i < events.length; i++) {
        if (SUB_EVENT_RE.test(events[i].text)) { idx = i; break; }
      }
      const found = idx >= 0;
      cursor = found ? idx + 1 : events.length;
      paint();
      if (cursor >= events.length) stop();
      checkComplete();
      return found;
    },
    setDelay(ms) { delay = ms; if (timer) start(); },
    isDone() { return cursor >= events.length; },
    resume() { if (!completed) start(); },
    stop,
  };
}

const PLAYBACK_SPEEDS = [
  {label: "Slower", ms: 1400},
  {label: "Normal", ms: 650},
  {label: "Faster", ms: 250},
];

// `withSkipButtons` (default true): the plain, already-fully-simulated
// report view (friendly/draft/tournament-detail matches run without the
// live-pause toggle) knows its ENTIRE event list up front, so "skip to next
// substitution"/"skip to end" are unambiguous local operations over that
// full list. The live/pausable view (`renderLiveMatchState`) only ever
// knows the small handful of events in the *current* paused chunk (since
// future minutes haven't been simulated yet) - reusing these same two
// buttons there made "skip to next substitution" and "skip to end" often
// reveal the exact same tiny chunk (confusingly identical), since there's
// nothing meaningfully different to skip *to* within 1-4 minutes of drives.
// The live view instead gets its own, unambiguous backend-driven controls
// (see `renderLiveMatchState`'s "Skip to next substitution point"/"Skip to
// end of match" buttons) and passes `withSkipButtons: false` here to keep
// only the speed selector (still a nice touch for animating a chunk's
// reveal) without the confusing duplicate skip buttons.
function playbackControlsHtml(idPrefix, withSkipButtons) {
  const skipButtons = withSkipButtons === false ? "" : `
      <button id="${idPrefix}-skip-sub">Skip to next substitution</button>
      <button id="${idPrefix}-skip-end">Skip to end</button>`;
  return `
    <div class="row">
      <label class="muted">Playback speed:
        <select id="${idPrefix}-speed">
          ${PLAYBACK_SPEEDS.map((s, i) => `<option value="${s.ms}" ${i === 1 ? "selected" : ""}>${s.label}</option>`).join("")}
        </select>
      </label>${skipButtons}
    </div>`;
}

function wirePlaybackControls(idPrefix, reveal) {
  const speedSel = document.getElementById(`${idPrefix}-speed`);
  const skipSubBtn = document.getElementById(`${idPrefix}-skip-sub`);
  const skipEndBtn = document.getElementById(`${idPrefix}-skip-end`);
  if (speedSel) speedSel.onchange = () => reveal.setDelay(parseInt(speedSel.value, 10));
  if (skipSubBtn) {
    skipSubBtn.onclick = () => {
      const found = reveal.skipToNextEvent();
      const status = document.getElementById(`${idPrefix}-skip-status`);
      if (status) {
        setStatus(status, found ? "" : "No more injuries/substitutions in this match - showing full time.");
      }
    };
  }
  if (skipEndBtn) skipEndBtn.onclick = () => reveal.skipToEnd();
}

// `startRevealed`: true skips the paced-reveal animation entirely, showing
// every event and the final score/stats immediately. Used when a live/
// pausable match (friendly, tournament, or draft) finishes - the user
// already watched it unfold checkpoint by checkpoint (or explicitly chose
// "Skip to end of match"), so re-animating the *entire* match from minute 0
// here would be a confusing, redundant ~30-second replay, not a reveal of
// anything new. A genuinely fresh, never-before-seen report (a plain
// "Run match" with no live toggle, or a tournament match clicked open from
// "Results so far") still animates from 0 by default.
// FM style: once a report is actually showing, the team-building panels
// above it are done being useful and just push the result down the page
// (the exact "sonuçlar alttan gitmemiş" scroll complaint) - collapse them
// and offer a one-click way back. Keyed by the report box's own id so this
// stays a no-op for any `renderReport` caller with no matching setup block
// (e.g. a tournament fixture's in-place report, which already hides its
// own setup via `setSetupSectionsVisible`).
const REPORT_SETUP_IDS = {
  report: "friendly-setup", "draft-report": "draft-setup",
  // Classic Matches: both the human draft panel AND the AI's own
  // auto-drafted lineup panel (`#classic-match-setup`, wraps both) stayed
  // fully expanded through the whole match AND the finished report - the
  // single worst overflow found in the user's own mode-by-mode audit
  // (~2500px on the finished report alone).
  "classic-live-area": "classic-match-setup",
};
function collapseReportSetup(targetId) {
  const setupId = REPORT_SETUP_IDS[targetId || "report"];
  if (!setupId) return "";
  const setupEl = document.getElementById(setupId);
  if (!setupEl) return "";
  setupEl.classList.add("hidden");
  const btnId = `${setupId}-restore`;
  setTimeout(() => {
    const btn = document.getElementById(btnId);
    if (btn) btn.onclick = () => { setupEl.classList.remove("hidden"); btn.closest(".row").remove(); };
  }, 0);
  return `<div class="row"><button id="${btnId}">Change teams / new match</button></div>`;
}

function renderReport(data, targetId, startRevealed) {
  const box = document.getElementById(targetId || "report");
  const statRows = Object.entries(data.stats).map(([name, s]) => `
    <tr><td>${name}</td><td>${s.tries}</td><td>${s.penalty_goals}</td><td>${s.drop_goals}</td>
    <td>${s.turnovers_won}</td><td>${s.handling_errors}</td><td>${s.penalties_conceded}</td>
    <td>${s.yellow_cards}/${s.red_cards}</td><td>${s.territory_pct}%</td>
    <td>${s.injuries}</td><td>${s.substitutions}</td>
    <td>${s.carries ?? 0}</td><td>${s.metres_gained ?? 0}</td><td>${s.passes ?? 0}</td>
    <td>${s.tackles_made ?? 0}/${s.tackles_missed ?? 0}</td><td>${s.rucks_won ?? 0}</td>
    <td>${s.scrums_won ?? 0}</td><td>${s.lineouts_won ?? 0}</td></tr>`).join("");
  const pomLine = data.player_of_the_match
    ? (() => {
        const pom = data.player_of_the_match;
        // Show BOTH club and nation when both are actually known; `nation`
        // itself already means "club" for a club-pool player (see
        // `club_pool_builder.py`), so only fall back to it alone when
        // `club` wasn't separately captured (the user's own explicit
        // request: show whichever of the two is known, both if both are).
        const affiliation = pom.club && pom.club !== pom.nation ? `${pom.club}, ${pom.nation}` : pom.nation;
        return `<p><strong>Player of the Match:</strong> ${pom.name} (${affiliation}, ${pom.natural_position})</p>`;
      })()
    : "";
  // A team's natural kick-vs-carry tendency, purely derived from its own
  // starting lineup's kicking/handling sub-ratings (`team_tactical_identity`
  // in match_engine.py) - a real, attribute-driven label, not flavor text.
  const tacticalLine = data.tactical_identity
    ? `<p class="muted">` + Object.entries(data.tactical_identity)
        .map(([team, label]) => {
          const defLabel = data.defensive_identity?.[team];
          return defLabel ? `${team}: ${label} · ${defLabel}` : `${team}: ${label}`;
        }).join(" | ") + `</p>`
    : "";
  // Team strength/ranking system: squad quality (a snapshot of this
  // lineup's own real player ratings) shown next to the rating swing this
  // specific result produced (if a ranking tracker was in play - a plain
  // friendly/draft match has neither) - deliberately kept as two separate
  // numbers, not blended into one, so a team visibly over/under-performing
  // its own squad quality is something the user can actually see.
  const swingText = v => (v === null || v === undefined) ? "" : ` (${v > 0 ? "+" : ""}${v} ranking pts)`;
  const squadQualityLine = data.squad_quality
    ? `<p class="muted">` + Object.entries(data.squad_quality)
        .map(([team, score]) => {
          const swing = team === data.home_name ? data.rating_swing_home : data.rating_swing_away;
          return `${team} squad quality: ${score}/100${swingText(swing)}`;
        }).join(" | ") + `</p>`
    : "";
  // A knockout fixture (`decide_winner`/Classic Match `must_have_winner`)
  // that was still level after extra time + sudden death - decided by a
  // kicking competition. The scoreline itself stays tied (never changed by
  // a shootout - see `MatchResult.shootout_winner`), so this note is the
  // only place the frontend shows who actually went through.
  const shootoutLine = data.shootout_winner
    ? `<p><strong>Decided by a kicking competition:</strong> ${data.shootout_winner} win it` +
      (data.shootout_detail
        ? ` ${data.shootout_detail.home.made}-${data.shootout_detail.away.made}.</p>`
        : `.</p>`)
    : "";
  const scorerRows = (data.top_scorers || []).slice(0, 6).map(s =>
    `<tr><td>${s.name}</td><td>${s.team}</td><td>${s.points}</td><td>${s.tries}</td><td>${s.conversions}</td><td>${s.penalty_goals}</td></tr>`
  ).join("");
  // Match stats/analysis system (match-engine-depth Phase 16): a second,
  // separate "advanced stats" table for the new DERIVED percentages
  // (possession/success rates/kicking accuracy/red zone efficiency) - kept
  // apart from the main box score above rather than cramming an already
  // 17-column table even wider.
  const pct = v => (v === null || v === undefined) ? "-" : `${v}%`;
  const advancedStatRows = Object.entries(data.stats || {}).map(([name, s]) => `
    <tr><td>${name}</td><td>${s.possession_pct ?? "-"}%</td>
    <td>${s.defenders_beaten ?? 0}</td><td>${s.turnovers_conceded ?? 0}</td><td>${s.rucks_lost ?? 0}</td>
    <td>${s.scrums_won ?? 0}/${s.scrums_contested ?? 0} (${pct(s.scrum_success_rate)})</td>
    <td>${s.lineouts_won ?? 0}/${s.lineouts_contested ?? 0} (${pct(s.lineout_success_rate)})</td>
    <td>${s.kicks_successful ?? 0}/${s.kicks_attempted ?? 0} (${pct(s.kicking_accuracy)})</td>
    <td>${s.kicking_metres ?? 0}</td>
    <td>${pct(s.try_conversion_rate)}</td>
    <td>${s.red_zone_tries ?? 0}/${s.red_zone_possessions ?? 0} (${pct(s.red_zone_efficiency)})</td></tr>`
  ).join("");
  // Inline-table equivalent of `ratingBadgeHtml` (which is `position:
  // absolute`, meant to sit pinned to a pitch marker's corner - not safe to
  // reuse verbatim inside a plain <td>). Same `sofascoreRatingColor` tiering
  // for visual consistency with the live rating badges, just laid out
  // inline instead of absolutely-positioned.
  const ratingCellHtml = r => (r === undefined || r === null)
    ? "-"
    : `<span class="rating-cell-badge" style="background:${sofascoreRatingColor(r)}">${r.toFixed(1)}</span>`;
  const performerRows = (data.top_performers || []).slice(0, 8).map(p => `
    <tr><td>${p.name}</td><td>${p.team}</td><td>${ratingCellHtml(p.rating10)}</td>
    <td>${p.tries}</td><td>${p.carries}</td><td>${p.metres_gained}</td>
    <td>${p.tackles_made}/${p.tackles_missed}</td><td>${p.turnovers_won}</td></tr>`
  ).join("");
  // "Injuries this match" - a clear, standalone section (not just buried in
  // the commentary log, see task notes) built straight from `data.injuries`
  // (`MatchResult.injury_details` server-side - who, which team, which
  // position, at what minute).
  const injuryRows = (data.injuries || []).map(inj => `
    <tr><td>${inj.minute}'</td><td>${inj.team}</td><td>${inj.player}</td><td>${inj.position}</td>
    <td>${inj.type || ""}</td><td>${inj.severity || ""}</td><td>${layoffText(inj.layoff_matches)}</td></tr>`
  ).join("");
  const injuryHtml = injuryRows
    ? `<h3>Injuries this match</h3><table class="stats">
        <tr><th>Minute</th><th>Team</th><th>Player</th><th>Position</th><th>Type</th><th>Severity</th><th>Expected out</th></tr>
        ${injuryRows}
      </table>`
    : "";
  // "Cards this match" - same convention as "Injuries this match" above,
  // built from `data.cards` (`MatchResult.card_details` server-side). A red
  // card that came from a second yellow to the same player is flagged so
  // it doesn't read like an ordinary straight red (see README/engine).
  const cardRows = (data.cards || []).map(c => `
    <tr><td>${c.minute}'</td><td>${c.team}</td><td>${c.player}</td>
    <td>${c.card_type === "red" ? "Red" : "Yellow"}</td>
    <td>${c.escalated_second_yellow ? "2nd yellow - sent off" : ""}</td></tr>`
  ).join("");
  const cardHtml = cardRows
    ? `<h3>Cards this match</h3><table class="stats">
        <tr><th>Minute</th><th>Team</th><th>Player</th><th>Card</th><th>Note</th></tr>
        ${cardRows}
      </table>`
    : "";
  const playbackId = `${targetId || "report"}-playback`;
  const fullEventsHtml = data.events.map(formatEventLine).join("");
  // `reportHtml` (used for the downloadable snapshot) always shows every
  // event - the paced reveal is a live-viewing animation only, never a
  // reason to ship an incomplete snapshot.
  const reportHtml = `
    <div id="scoreline">${data.scoreline}</div>
    ${shootoutLine}
    ${pomLine}
    ${tacticalLine}
    ${squadQualityLine}
    <div id="events">${fullEventsHtml}</div>
    <table class="stats">
      <tr><th>Team</th><th>Tries</th><th>Pens</th><th>DGs</th><th>Turnovers</th><th>Errors</th>
      <th>Pens conceded</th><th>Cards Y/R</th><th>Territory</th><th>Injuries</th><th>Subs</th><th>Carries</th><th>Metres</th><th>Passes</th><th>Tackles made/missed</th><th>Rucks won</th><th>Scrums won</th><th>Lineouts won</th></tr>
      ${statRows}
    </table>
    ${scorerRows ? `<h3>Top scorers</h3><table class="stats">
      <tr><th>Player</th><th>Team</th><th>Pts</th><th>Tries</th><th>Conv</th><th>Pens</th></tr>
      ${scorerRows}
    </table>` : ""}
    <h3>Advanced stats</h3>
    <table class="stats">
      <tr><th>Team</th><th>Possession</th><th>Defenders beaten</th><th>Turnovers conceded</th><th>Rucks lost</th>
      <th>Scrum success</th><th>Lineout success</th><th>Kicking accuracy</th><th>Kicking metres</th>
      <th>Try conversion</th><th>Red zone efficiency</th></tr>
      ${advancedStatRows}
    </table>
    ${performerRows ? `<h3>Top performers (match rating, 1-10)</h3><table class="stats">
      <tr><th>Player</th><th>Team</th><th>Rating</th><th>Tries</th><th>Carries</th><th>Metres</th><th>Tackles made/missed</th><th>Turnovers won</th></tr>
      ${performerRows}
    </table>` : ""}
    ${injuryHtml}
    ${cardHtml}`;
  // The final score/Player of the Match/box score are spoilers - they stay
  // hidden (`spoilersId`, class "hidden") until the paced reveal actually
  // reaches full time (naturally, or via "Skip to end"/"Skip to next
  // substitution" happening to land there), so watching the commentary
  // unfold still has suspense instead of giving the result away instantly.
  const spoilersId = `${playbackId}-spoilers`;
  // FM-style: box score stays always-visible (it's the headline result),
  // everything deeper (scorers/advanced stats/performers/injuries/cards)
  // sits behind one tab row - same split `renderTournamentReport` uses.
  const reportTabs = [];
  if (scorerRows) {
    reportTabs.push({id: `${playbackId}-tab-scorers`, label: "Top scorers", bodyHtml: `<table class="stats">
      <tr><th>Player</th><th>Team</th><th>Pts</th><th>Tries</th><th>Conv</th><th>Pens</th></tr>
      ${scorerRows}
    </table>`});
  }
  reportTabs.push({id: `${playbackId}-tab-advanced`, label: "Advanced stats", bodyHtml: `<table class="stats">
    <tr><th>Team</th><th>Possession</th><th>Defenders beaten</th><th>Turnovers conceded</th><th>Rucks lost</th>
    <th>Scrum success</th><th>Lineout success</th><th>Kicking accuracy</th><th>Kicking metres</th>
    <th>Try conversion</th><th>Red zone efficiency</th></tr>
    ${advancedStatRows}
  </table>`});
  if (performerRows) {
    reportTabs.push({id: `${playbackId}-tab-performers`, label: "Top performers", bodyHtml: `<table class="stats">
      <tr><th>Player</th><th>Team</th><th>Rating</th><th>Tries</th><th>Carries</th><th>Metres</th><th>Tackles made/missed</th><th>Turnovers won</th></tr>
      ${performerRows}
    </table>`});
  }
  if (injuryHtml) reportTabs.push({id: `${playbackId}-tab-injuries`, label: "Injuries", bodyHtml: injuryHtml});
  if (cardHtml) reportTabs.push({id: `${playbackId}-tab-cards`, label: "Cards", bodyHtml: cardHtml});
  // The playback-speed/skip-to-end controls are useful but shouldn't be
  // the first thing on screen for a fresh reveal (user: "Playback speed...
  // kısımlarının gözükmemesi lazım") - tucked behind a closed-by-default
  // <details> disclosure instead of a permanently-visible row, same
  // "don't show it unless asked for" spirit as this session's tab groups.
  const liveHtml = `
    <details class="playback-controls-disclosure">
      <summary class="muted">Playback controls</summary>
      ${playbackControlsHtml(playbackId)}
      <div class="row muted" id="${playbackId}-skip-status"></div>
    </details>
    ${zoneBarHtml(`${playbackId}-zonebar`)}
    <div id="${spoilersId}" class="${startRevealed ? "" : "hidden"}">
      <div id="scoreline">${data.scoreline}</div>
      ${shootoutLine}
      ${pomLine}
      ${tacticalLine}
      ${squadQualityLine}
      <table class="stats">
        <tr><th>Team</th><th>Tries</th><th>Pens</th><th>DGs</th><th>Turnovers</th><th>Errors</th>
        <th>Pens conceded</th><th>Cards Y/R</th><th>Territory</th><th>Injuries</th><th>Subs</th><th>Carries</th><th>Metres</th><th>Passes</th><th>Tackles made/missed</th><th>Rucks won</th><th>Scrums won</th><th>Lineouts won</th></tr>
        ${statRows}
      </table>
      ${tabGroupHtml(`${playbackId}-tabs`, reportTabs)}
    </div>
    <div id="${playbackId}-events" class="events"></div>`;
  // The downloadable HTML snapshot button is deliberately not rendered
  // (user: "o butonu kaldıralım... belki daha işe yaracak bir şey
  // olacağını düşünürsek ekleyebiliriz") - the underlying mechanism
  // (`downloadHtmlSnapshot`/`reportHtml`) stays intact and unused for now,
  // so it can be re-surfaced later without rebuilding it.
  box.innerHTML = collapseReportSetup(targetId) + liveHtml;
  wireTabGroups(box);
  const eventsEl = document.getElementById(`${playbackId}-events`);
  const reveal = startPacedReveal(playbackId, eventsEl, data.events, startRevealed ? data.events.length : 0, undefined, () => {
    const spoilers = document.getElementById(spoilersId);
    if (spoilers) spoilers.classList.remove("hidden");
  }, (h, a) => {
    // The spoilers scoreline stays hidden until the reveal completes (see
    // above), but keep its text in sync with the reveal cursor the whole
    // time anyway, same as the always-visible live-match scoreboard - so
    // the instant it's unhidden (naturally or via a skip) it already shows
    // the right (by then final) score, never a stale one.
    const spoilersScoreline = document.querySelector(`#${spoilersId} #scoreline`);
    if (spoilersScoreline) spoilersScoreline.textContent = scorelineWithScore(data.scoreline, data.score_home, data.score_away, h, a);
  }, data.home_advantage_for);
  wirePlaybackControls(playbackId, reveal);
}

