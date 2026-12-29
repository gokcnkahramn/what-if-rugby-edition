// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Classic Matches mode =====================
// Replay one of 25 real, sourced, Tier-A matches (Rugby World Cup 1995-2023,
// Six Nations/Rugby Championship 2018+). No new drafting UI, no new
// live-match mechanism: two normal `TeamBuilder`s in `fixedPool` mode (same
// pattern Season/Draft/Tournament modes already use) draft from that
// match's exact real player pools, then the existing live-match flow
// (`startLiveMatch`/`renderLiveMatchState`) runs unchanged. Only
// `/api/classic_matches/...` is new.

let classicInitialized = false;
let classicFocusBuilder = null;
let classicCurrentMatchId = null;

const TOURNAMENT_LABEL = {
  rwc: "Rugby World Cup",
  six_nations: "Six Nations",
  rugby_championship: "Rugby Championship",
};

function starsHtml(earned, cap) {
  let out = "";
  for (let i = 0; i < cap; i++) out += i < earned ? "★" : "☆";
  return out;
}

async function updateClassicMatchCount() {
  // The home-screen card text used to hardcode "25 real, famous/surprising
  // matches", which went stale the moment the catalog grew via Tier B - now
  // computed from the actual `/api/classic_matches` response so it never
  // needs a manual fix again.
  try {
    const data = await api("/api/classic_matches");
    const count = Object.values(data.tournaments).reduce((sum, matches) => sum + matches.length, 0);
    const el = document.getElementById("classic-match-count");
    if (el) el.textContent = `${count} real, famous/surprising`;
  } catch (e) {
    // leave the fallback text in place - this is a label nicety only
  }
}

async function enterClassicMatchesMode() {
  // Re-entering the list (menu, or the "Classic Matches" breadcrumb) always
  // restores the list view - even if a specific match's own breadcrumb
  // level is currently showing (see `startClassicMatch`'s own `navTo`).
  navTo("screen-classic-matches", "Classic Matches", () => {
    showScreen("screen-classic-matches");
    renderActiveEngineNote();
    setClassicMatchListVisible(true);
    document.getElementById("classic-match-detail").innerHTML = "";
  });
  randomizeBackground();
  if (classicInitialized) return;
  classicInitialized = true;

  const modeSelect = document.getElementById("classic-mode-select");
  modeSelect.onchange = async () => {
    const status = document.getElementById("classic-settings-status");
    setStatus(status, "saving...");
    try {
      await api("/api/classic_matches/settings", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mode: modeSelect.value}),
      });
      setStatus(status, "");
      await loadClassicMatchesList();
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  document.getElementById("classic-reset-progress-btn").onclick = async () => {
    const status = document.getElementById("classic-settings-status");
    if (!confirm("Reset earned star progress for every Classic Match? This can't be undone.")) return;
    setStatus(status, "resetting...");
    try {
      await api("/api/classic_matches/reset_progress", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({}),
      });
      setStatus(status, "");
      await loadClassicMatchesList();
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  await loadClassicMatchesList();
}

// Classic Matches wants the real, EDITION-SPECIFIC Rugby World Cup emblem
// for an RWC entry (`competition_logos.COMPETITION_LOGO_PAGES`'s
// `"rwc_<year>"` keys, 1995-2023) rather than the generic current-era
// logo every other mode uses - Six Nations/Rugby Championship entries
// don't have a distinct emblem per individual year, so they fall back to
// the same generic competition logo Tournament mode's own cards use.
const CLASSIC_GENERIC_LOGO_CODE_BY_TOURNAMENT = {
  rwc: "world_cup", six_nations: "six_nations", rugby_championship: "rugby_championship",
};
// The `COMPETITION_LOGOS` code for THIS match's own real edition/year where
// we have one (e.g. "rwc_2003" for the real 2003 Rugby World Cup emblem),
// falling back to the competition's generic current logo code - shared by
// the Classic Matches card list (`classicLogoSrc`) AND the live-match
// scoreboard's own center crest (kickoff passes this straight through as
// `competitionKey`) so the two always show the exact same edition's logo,
// not the list showing 1995's emblem while the live scoreboard showed
// whichever World Cup is "current" (user-reported mismatch).
function classicLogoCode(match) {
  const yearCode = match.tournament === "rwc" ? `rwc_${match.year}` : null;
  const genericCode = CLASSIC_GENERIC_LOGO_CODE_BY_TOURNAMENT[match.tournament] || null;
  return (yearCode && COMPETITION_LOGOS[yearCode] && yearCode) || genericCode || null;
}
// A big showcase image for a Classic Matches card (same visual size the
// Trophy Cabinet uses), but the LOGO for that match's own real edition/year
// where we have one (e.g. the real 2003 Rugby World Cup emblem), falling
// back to the competition's generic current logo - never a trophy photo,
// that's Trophy Cabinet-only per the user.
function classicLogoSrc(match) {
  const code = classicLogoCode(match);
  return (code && COMPETITION_LOGOS[code]) || null;
}

function classicMatchRowHtml(match, starCap) {
  const src = classicLogoSrc(match);
  const imgHtml = src
    ? `<img src="${src}" alt="" style="width:100%;max-width:220px;height:140px;object-fit:contain;">`
    : "";
  return `
    <div class="card classic-match-card" style="align-items:center;text-align:center">
      ${imgHtml}
      <div class="row">
        <button class="classic-match-btn" data-id="${match.id}" data-name="${match.display_name}">${match.display_name}
          (${match.home_name} v ${match.away_name})</button>
        <span class="muted">${starsHtml(match.best_stars, starCap)}</span>
      </div>
      <p class="muted">${match.blurb} Real score: ${match.real_score}.</p>
    </div>`;
}

async function loadClassicMatchesList() {
  const listBox = document.getElementById("classic-matches-list");
  listBox.innerHTML = `<p class="muted">Loading...</p>`;
  const data = await api("/api/classic_matches");
  document.getElementById("classic-mode-select").value = data.mode;
  const starCap = data.mode === "5" ? 5 : 3;

  const order = ["rwc", "six_nations", "rugby_championship"];
  listBox.innerHTML = order.filter(t => data.tournaments[t]).map(tournament => {
    const matches = data.tournaments[tournament];
    // A responsive grid (same `auto-fill`/`minmax` convention `.card-grid`/
    // `#tournament-panels` already use), not one full-width card per
    // match stacked vertically - dozens of matches (Six Nations/Rugby
    // Championship combine both tiers) used to need a long scroll to see
    // even inside one already-expanded tournament section.
    const body = `<div class="classic-match-grid">${matches.map(m => classicMatchRowHtml(m, starCap)).join("")}</div>`;
    return collapsibleHtml(`classic-${tournament}`, TOURNAMENT_LABEL[tournament] || tournament, body, false);
  }).join("");
  wireCollapsibles(listBox);
  listBox.querySelectorAll(".classic-match-btn").forEach(btn => {
    btn.onclick = () => startClassicMatch(btn.dataset.id, btn.dataset.name);
  });
}

function setClassicMatchListVisible(visible) {
  // Once a specific match is actually picked, showing the full list of
  // every other Classic Match (and the mode/reset-progress controls)
  // alongside it was pure clutter - the user's own reported feedback.
  ["classic-matches-list", "classic-match-list-controls"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = visible ? "" : "none";
  });
}

async function startClassicMatch(matchId, displayName) {
  classicCurrentMatchId = matchId;
  // A real breadcrumb level ("Classic Matches / <match name>"), not just
  // hiding the list in place - the user's own reported feedback: picking a
  // match should feel like navigating to its own page, the same way every
  // other mode's own sub-screens already do, with a real "back" via the
  // breadcrumb trail instead of an ad-hoc "Back to list" button.
  navTo(`classic-match-${matchId}`, displayName || "Match", () => {
    showScreen("screen-classic-matches");
    setClassicMatchListVisible(false);
  });
  const detailBox = document.getElementById("classic-match-detail");
  detailBox.innerHTML = `<p class="muted">Resolving real player pools (first time for a given
    match/season may hit the network)...</p>`;
  try {
    const res = await api(`/api/classic_matches/${matchId}/start`, {method: "POST"});
    renderClassicMatchDraft(res);
  } catch (e) {
    showError(detailBox, `Could not start this match: ${e.message || e}`);
  }
}

function classicAutoLineupHtml(auto) {
  // Same visual language as the real, interactive `TeamBuilder` panel
  // right next to it (an <h2> title, a `table.stats`-styled lineup, the
  // exact "Bench (by natural-position rating): ..." phrasing TeamBuilder's
  // own finish screen already uses) - this side is never draftable (the
  // opponent always auto-drafts in Classic Matches), but it should still
  // look like the same kind of panel, not a visually unrelated plain
  // table bolted on next to it (the user's own reported feedback).
  const rows = auto.lineup.map(s => `<tr><td>${s.position}</td><td>${logoImgHtml(auto.code || auto.name, 16)}${s.name}</td></tr>`).join("");
  const benchText = auto.bench.length ? auto.bench.join(", ") : "(none left)";
  return `
    <h2>${logoImgHtml(auto.code || auto.name, 22)}${auto.name} <span class="muted" style="font-size:0.7rem">(auto-drafted)</span></h2>
    <table class="stats"><tr><th>Position</th><th>Player</th></tr>${rows}</table>
    <p class="muted">Bench (by natural-position rating): ${benchText}</p>`;
}

// Real venue/weather line for a Classic Match's draft screen - `weather`
// is `/api/classic_matches/<id>/start`'s own `weather` field (real venue
// name/city + a real historical-weather classification for that match's
// real date, via Open-Meteo - see `historical_weather.py`). Required
// attribution for Open-Meteo's CC BY 4.0 licence lives here too, right
// next to the data it licenses.
function classicVenueWeatherHtml(weather) {
  if (!weather || !weather.venue_name) return "";
  const temp = weather.real_temperature_max_c != null ? `, ${Math.round(weather.real_temperature_max_c)}°C` : "";
  return `<p class="muted">${weather.venue_name}, ${weather.venue_city} - real conditions: ${weather.real_conditions}${temp}
    (<a href="https://open-meteo.com/" target="_blank" rel="noopener">weather data by Open-Meteo.com</a>)</p>`;
}

function renderClassicMatchDraft(startRes) {
  const match = startRes.match;
  const focus = startRes.focus;
  const auto = startRes.auto;
  const weather = startRes.weather;
  const focusIsHome = match.focus_team === "home";
  const detailBox = document.getElementById("classic-match-detail");
  detailBox.innerHTML = `
    <div id="classic-match-setup">
      <h3>${match.display_name}</h3>
      <p class="muted">${match.blurb} Real score: ${match.real_score}.</p>
      ${classicVenueWeatherHtml(weather)}
      <p class="muted">Base objectives: ${match.base_objectives.join(" / ")}</p>
      <p class="muted">Bonus objectives: ${match.bonus_objectives.join(" / ")}</p>
      <div class="team-mgmt-cols">
        <div class="panel" id="panel-classic_focus"></div>
        <div class="panel" id="panel-classic_auto">${classicAutoLineupHtml(auto)}</div>
      </div>
      <div class="row">
        <button id="classic-kickoff-btn">Kick off</button>
        <span class="muted" id="classic-kickoff-status"></span>
      </div>
    </div>
    <div id="classic-live-area"></div>
    <div id="classic-results-area"></div>`;

  classicFocusBuilder = new TeamBuilder("classic_focus", {
    title: `Draft ${focus.name}'s XV (${focusIsHome ? "home" : "away"})`,
    fixedName: focus.name, fixedPool: focus.pool,
  });

  document.getElementById("classic-kickoff-btn").onclick = async () => {
    const status = document.getElementById("classic-kickoff-status");
    if (!classicFocusBuilder.teamId) {
      showError(status, `Click "Save team" first.`);
      return;
    }
    document.getElementById("classic-results-area").innerHTML = "";
    setStatus(status, "kicking off...");
    try {
      const homeTeamId = focusIsHome ? classicFocusBuilder.teamId : auto.team_id;
      const awayTeamId = focusIsHome ? auto.team_id : classicFocusBuilder.teamId;
      // Phase 2 of the global engine switch: a spatial-engine replay skips
      // `decide_winner`/`weather`/`home_advantage`/`cheer_for` (none of
      // those exist on this engine yet - same Phase 1 scope cut Friendly
      // match already accepted) and grades through `completeClassicMatch`'s
      // own `spatial_session_id` branch instead of `session_id`.
      if (getSelectedEngine() === "spatial") {
        await startSpatialModeMatch(
          homeTeamId, awayTeamId, null, [focusIsHome ? "home" : "away"],
          "classic-live-area", "spatial-controlled-classic",
          (data) => {
            document.getElementById("classic-live-area").innerHTML = `
              <h3>Full time</h3>
              <p>${data.state.home_name} <strong>${data.state.score_home} - ${data.state.score_away}</strong> ${data.state.away_name}</p>
              <p class="muted">Spatial-engine matches don't have a full box-score report yet - objectives
                that need stats this engine doesn't track yet will show as not met.</p>`;
            completeClassicMatch(match.id, null, data.session_id);
          },
          classicLogoCode(match),
        );
        setStatus(status, "");
        return;
      }
      const state = await api("/api/match/live/start", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          home_team_id: homeTeamId, away_team_id: awayTeamId,
          decide_winner: !!match.must_have_winner,
          weather: (weather && weather.real_conditions) || "dry",
          pre_match: true, // see `renderPreMatchScreen`
          // `match.cheer_for` (see `_classic_match_cheer_for` in
          // api_classic_matches.py) is already the real team NAME that
          // should get the crowd-cheer sfx - a real Six Nations/Rugby
          // Championship round's genuine home side, or a World Cup
          // match's real host nation regardless of which catalog slot
          // (home/away) it's in - or `null` for a genuinely neutral venue.
          // `home_advantage` (the real in-match STAT boost, scoped to
          // whichever team is in the HOME slot) only applies when the
          // advantaged side happens to already be there - `homeTeamId`
          // above always corresponds to `match.home_name`.
          home_advantage: match.cheer_for === match.home_name,
          cheer_for: match.cheer_for,
        }),
      });
      setStatus(status, "");
      renderLiveMatchState(state, (finishedState) => {
        completeClassicMatch(match.id, finishedState.session_id);
      }, "classic-live-area", focusIsHome ? "home" : "away", "classic-live-area", false,
         classicLogoCode(match));
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

function classicObjectiveListHtml(items, passed) {
  if (!items.length) return "<p class=\"muted\">(none in this mode)</p>";
  return `<ul>${items.map(o => `<li>${passed ? "✓" : "✗"} ${o.description}</li>`).join("")}</ul>`;
}

async function completeClassicMatch(matchId, sessionId, spatialSessionId) {
  const resultsBox = document.getElementById("classic-results-area");
  resultsBox.innerHTML = `<p class="muted">Grading against the real match's story...</p>`;
  try {
    const res = await api(`/api/classic_matches/${matchId}/complete`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(spatialSessionId ? {spatial_session_id: spatialSessionId} : {session_id: sessionId}),
    });
    resultsBox.innerHTML = `
      <h3>Result: ${starsHtml(res.stars, res.star_cap)} (real score: ${res.real_score})</h3>
      <p class="muted">Best ever for this match: ${starsHtml(res.best_stars, res.star_cap)}</p>
      <h4>Objectives met</h4>
      ${classicObjectiveListHtml(res.objectives_passed, true)}
      <h4>Objectives not met</h4>
      ${classicObjectiveListHtml(res.objectives_failed, false)}`;
    await loadClassicMatchesList();
  } catch (e) {
    showError(resultsBox, `Could not grade this match: ${e.message || e}`);
  }
}

// -- Experimental "Animation test" mode (deneysel) -----------------------
// A completely separate, no-team-building sandbox: a fixed Hall of Fame
// Legends vs. 2026 World Rugby Dream Team match (`/api/experimental/
// legends_vs_dreamteam`), used only to try a genuinely continuous
// (lerp/`requestAnimationFrame`-driven) player-movement pitch animation
// against, plus a few refined real-rugby set-piece shapes (a proper 3-row
// scrum, front/middle/back lineout jumpers, and a visible 10m defensive
// penalty retreat). Deliberately does NOT touch `computePlayerPositions`/
// `updatePitchSvg`/`renderLiveMatchState`/any existing mode's entry
// function - every existing pitch diagram keeps its current snap-to-event
// behavior untouched. `pitchSvgHtml`/`pitchFrameSvg`/`playerDotMarkup`/
// `ballDotMarkup`/`ballPosition`/`resolveTeamColors`/`tacticAdjustedOffset`/
// `ATTACK_FORMATION`/`DEFENSE_FORMATION`/`QUICK_TAP_FORMATION`/
// `POSTS_KICK_FORMATION`/`penaltyFormationKind`/`forcedPhaseVariants`/
// `seededRandom01`/`clamp`/`ZONE_X`/`SIDE_Y` are all reused AS-IS (read-only)
// from the existing system above - only genuinely new shapes get new tables.

// A real 3-row scrum (front row tight; 2 locks bound directly behind/
// between them; back row - 2 flankers either side + Number 8 at the very
// base) - the generic open-play ATTACK_FORMATION above doesn't model this
// at all (no "scrum" entry in its specialTable switch), so a penalty's own
// "opt for a scrum instead of the kick" choice fell back to a generic
// open-play shape; this gives it its own real one.
const EXPERIMENTAL_SCRUM_FORMATION = {
  "Loosehead Prop": {dx: -1, dy: -3}, "Hooker": {dx: -1, dy: 0}, "Tighthead Prop": {dx: -1, dy: 3},
  "Lock (4)": {dx: -3, dy: -1.3}, "Lock (5)": {dx: -3, dy: 1.3},
  "Blindside Flanker": {dx: -4.5, dy: -5}, "Openside Flanker": {dx: -4.5, dy: 5}, "Number 8": {dx: -5.5, dy: 0},
  "Scrum-half": {dx: -2.5, dy: 2.2},
  "Fly-half": {dx: -9, dy: -3},
  "Inside Centre": {dx: -11, dy: -6}, "Outside Centre": {dx: -13.5, dy: 8},
  "Left Wing": {dx: -14, dy: -34, farDy: -40}, "Right Wing": {dx: -14, dy: 34, farDy: 40},
  "Fullback": {dx: -23, dy: 0.5},
};
// A lineout with real front/middle/back jumping options along the line
// (props/hooker at the front near the throw, locks in the middle, back
// row at the back) - the existing LINEOUT_FORMATION bunches every forward
// within 1.5 units of each other; this spreads them into real thirds.
// Forwards' `dy` here means "real distance from the true touchline,
// moving infield" - `computeExperimentalPlayerPositions` anchors these 8
// positions (see `SCRUM_PACK_POSITIONS` below) to the real touchline edge
// for whichever side this lineout is actually on, instead of the generic
// left/middle/right band center every other formation uses. The thrower
// (hooker) genuinely stands AT the boundary (dy=0) - the user's own
// complaint was exactly that this wasn't true before - with the rest of
// the line spreading a realistic short distance infield, matching the
// real front/middle/back jumper spread in law diagrams. Backs keep the
// OLD band-center convention below (unaffected) - they don't literally
// stand at the touchline in a real lineout, only the jump line itself does.
const EXPERIMENTAL_LINEOUT_FORMATION = {
  "Hooker": {dx: -1, dy: 0},
  "Loosehead Prop": {dx: -1.2, dy: 2}, "Tighthead Prop": {dx: -1.2, dy: 2.8},
  "Lock (4)": {dx: -1, dy: 5.2}, "Lock (5)": {dx: -1, dy: 6},
  "Blindside Flanker": {dx: -1, dy: 8.3}, "Openside Flanker": {dx: -1, dy: 9},
  "Number 8": {dx: -1, dy: 11.5},
  "Scrum-half": {dx: -3, dy: -11},
  "Fly-half": {dx: -9, dy: 0}, "Inside Centre": {dx: -11, dy: 0}, "Outside Centre": {dx: -13, dy: 0},
  "Left Wing": {dx: -14, dy: -34, farDy: -40}, "Right Wing": {dx: -14, dy: 34, farDy: 40},
  "Fullback": {dx: -20, dy: 0.5},
};
// A real, universal rugby law: whichever of the 3 penalty choices
// (posts/touch/quick tap) the attacking side picks, the DEFENDING side
// must retreat a full 10m from the mark. ~1.9 diagram units per metre of
// real pitch length (see `ZONE_X`'s own derivation above), so 10m is ~19
// units - applied as an extra retreat on top of the normal defensive shape
// (the existing system has no such retreat at all: a penalty's
// `specialTable` only ever applies to the attacking side, never the
// defense, via `penaltyFormationKind`'s own `e.team !== teamName` check).
const EXPERIMENTAL_PENALTY_RETREAT_DX = 19;

function experimentalPenaltyAttacker(e, homeName, awayName) {
  if (penaltyFormationKind(e, homeName)) return homeName;
  if (penaltyFormationKind(e, awayName)) return awayName;
  return null;
}

function computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, opts) {
  const shapeScale = opts && opts.shapeScale !== undefined ? opts.shapeScale : 1;
  const retreatScale = opts && opts.retreatScale !== undefined ? opts.retreatScale : 1;
  const x0 = ZONE_X[e.zone] ?? 75;
  const y0 = SIDE_Y[e.side] ?? 50;
  const forced = forcedPhaseVariants(e.text);
  const penaltyAttacker = experimentalPenaltyAttacker(e, homeName, awayName);
  const positions = [];
  for (const [lineup, teamName, isHome] of [[homeLineup, homeName, true], [awayLineup, awayName, false]]) {
    const isNear = teamName === e.team;
    const attackShape = (isHome ? e.home_attack_shape : e.away_attack_shape) ?? 0;
    const defensiveStyle = (isHome ? e.home_defensive_style : e.away_defensive_style) ?? 0;
    const kickTendency = (isHome ? e.home_kick_tendency : e.away_kick_tendency) ?? 0;
    const penaltyKind = penaltyFormationKind(e, teamName);
    const kickInfo = kickAttemptInfo(e);
    let specialTable = penaltyKind === "touch" ? EXPERIMENTAL_LINEOUT_FORMATION
      : penaltyKind === "quick_tap" ? QUICK_TAP_FORMATION
      : penaltyKind === "posts" ? POSTS_KICK_FORMATION
      : penaltyKind === "scrum" ? EXPERIMENTAL_SCRUM_FORMATION
      // Same "waiting on the kick" shape for a conversion attempt - no
      // `penaltyFormationKind` of its own (not a penalty), kicking team only.
      : (kickInfo && e.team === teamName) ? POSTS_KICK_FORMATION
      : null;
    // A genuine scrum/lineout-origin drive (a knock-on, forward pass, or a
    // kick to touch) is far more common than a penalty's own "opt for a
    // scrum"/"kick to touch" choice above, but had NO special-formation
    // table at all until now - both packs/both lineout lines really do
    // form up for these too, not just the rarer penalty-choice case.
    if (!specialTable) {
      const text = e.text || "";
      if (text.includes("scrum")) specialTable = EXPERIMENTAL_SCRUM_FORMATION;
      else if (text.includes("lineout") || text.includes("kick to the corner")) specialTable = EXPERIMENTAL_LINEOUT_FORMATION;
    }
    const isPenaltyDefender = !!penaltyAttacker && penaltyAttacker !== teamName;
    const variantSeed = `${e.minute}|${teamName}|${isNear ? "atk" : "def"}`;
    let variant;
    if (isNear) {
      variant = (forced && forced.attack) || (seededRandom01(variantSeed) < 0.5 + attackShape * 0.3 ? "crash" : "wide");
    } else {
      variant = (forced && forced.defense) || (seededRandom01(variantSeed) < 0.5 + defensiveStyle * 0.3 ? "press" : "cover");
    }
    const xSign = isHome ? 1 : -1;
    for (const slot of lineup) {
      let dx, dy;
      let yAnchor = y0;
      if (specialTable) {
        const offsets = specialTable[slot.position] || {dx: 0, dy: 0};
        dx = offsets.dx * shapeScale;
        dy = ((offsets.farDy !== undefined && !isNear) ? offsets.farDy : offsets.dy) * shapeScale;
        // The real lineout jump line forms perpendicular to the touchline,
        // thrower (hooker) right at the real boundary - anchor these 8
        // forwards to the actual touchline edge for this event's real
        // side, instead of the generic left/middle/right band center
        // every other formation uses (see `EXPERIMENTAL_LINEOUT_FORMATION`'s
        // own comment). Backs keep the ordinary band-center anchor below.
        if (specialTable === EXPERIMENTAL_LINEOUT_FORMATION && SCRUM_PACK_POSITIONS.includes(slot.position)) {
          // Was a bare `98`/`2` - the true SVG edge, predating the ad-board/
          // touchline work entirely, so a real lineout line rendered well
          // past the drawn touchline, overlapping the ad board itself
          // (user-reported, same root cause as the live pitch's own fix -
          // see `app_live_match.js`'s `computePlayerPositions`). Anchored to
          // the same inset-safe bound every other marker now uses, so a
          // lineout line hugs the ACTUAL touchline instead of the raw SVG
          // edge.
          yAnchor = e.side === "right" ? (100 - PITCH_PLAY_MARGIN - PITCH_DOT_RADIUS) : (PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS);
          dy = dy * (e.side === "right" ? -1 : 1);
        }
      } else {
        ({dx, dy} = tacticAdjustedOffset(slot.position, isNear, e.side, attackShape, defensiveStyle, kickTendency, variant));
        const jx = (seededRandom01(`${variantSeed}|${slot.name}|x`) - 0.5) * 3;
        const jy = (seededRandom01(`${variantSeed}|${slot.name}|y`) - 0.5) * 3;
        dx += jx; dy += jy;
        if (isPenaltyDefender) dx -= EXPERIMENTAL_PENALTY_RETREAT_DX * retreatScale;
      }
      positions.push({
        name: slot.name, position: slot.position, isHome,
        x: clamp(x0 + dx * xSign, 3, 147),
        y: clamp(yAnchor + dy, PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS, 100 - PITCH_PLAY_MARGIN - PITCH_DOT_RADIUS),
      });
    }
  }
  return positions;
}

const EXPERIMENTAL_LERP_FACTOR = 0.08;
const EXPERIMENTAL_EVENT_INTERVAL_MS = 1800;

// Watching the first version of this animation (every dot sharing the
// exact same EXPERIMENTAL_LERP_FACTOR, re-targeted at the exact same
// instant) looked like a synchronized robot swarm, not 30 individual
// athletes - confirmed by eye via screenshots, not just inferred from the
// math: every dot's position shifted by an identical delta frame to frame.
// Two small, deliberately understated fixes, not a full physics model:
// (1) each dot keeps its OWN stable speed multiplier (a cheap deterministic
// hash of its key, not re-randomized per frame, so a given player is
// consistently a bit quicker/slower all match, like a real athlete's own
// pace) instead of one constant for all 30 dots; (2) a tiny continuous
// idle wobble so a dot waiting on its next target doesn't read as a frozen
// statue between keyframes.
function experimentalDotSpeedFactor(key) {
  let h = 0;
  for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) >>> 0;
  // Spreads to roughly [0.058, 0.112] around the old flat 0.08 - enough to
  // visibly break lockstep without any single dot looking erratically fast
  // or sluggish.
  return 0.058 + (h % 1000) / 1000 * 0.054;
}

function experimentalDotKey(isHome, position) {
  return `${isHome ? "h" : "a"}|${position}`;
}

let experimentalAnimState = null;

function stopExperimentalAnimation() {
  if (!experimentalAnimState) return;
  clearInterval(experimentalAnimState.eventTimer);
  cancelAnimationFrame(experimentalAnimState.rafId);
  for (const t of experimentalAnimState.sequenceTimers || []) clearTimeout(t);
  experimentalAnimState = null;
}

// Real multi-keyframe sequences (match-engine-depth "Animation test" pass
// 2): the old version computed ONE target position per revealed event and
// let the continuous lerp in `experimentalPaint` glide straight to it -
// which looks like sliding between two screenshots, not a real athlete's
// movement, for anything more structured than open play. Recognized phase
// types (try/penalty/lineout/scrum) now play a short SCRIPTED SEQUENCE of
// 2-4 intermediate keyframes instead of one hop - still driven by the
// exact same per-frame exponential lerp in `experimentalPaint` (each
// keyframe just updates `state.targets` again partway through the event
// gap), so a generic/unrecognized phase (the old behavior) is simply the
// degenerate 1-keyframe case of this same engine, not a separate code path.
function experimentalSequenceKind(e) {
  const text = e.text || "";
  if (kickAttemptInfo(e)) return "kick";
  if (text.includes("TRY!")) return "try";
  if (text.includes("Penalty against")) return "penalty";
  if (text.includes("scrum")) return "scrum";
  if (text.includes("lineout") || text.includes("kick to the corner")) return "lineout";
  return "generic";
}

function experimentalMapFromPositions(positions) {
  const map = {};
  for (const p of positions) map[experimentalDotKey(p.isHome, p.position)] = {x: p.x, y: p.y};
  return map;
}

function experimentalFindHeroName(text) {
  const m = /TRY! ([^(]+) \(/.exec(text || "");
  return m ? m[1].trim() : null;
}

function experimentalFindJumperName(text) {
  const m = /([A-Za-zÀ-ÖØ-öø-ÿ'.\- ]+) climbs above everyone/.exec(text || "");
  return m ? m[1].trim() : null;
}

// The real 8 forwards who physically bind into a scrum (the scrum-half
// stands alongside but isn't part of the push itself) - used by the
// "push" keyframe below to shunt the WHOLE bound contact area in one
// real direction, not just nudge the ball on its own.
const SCRUM_PACK_POSITIONS = [
  "Loosehead Prop", "Hooker", "Tighthead Prop", "Lock (4)", "Lock (5)",
  "Blindside Flanker", "Openside Flanker", "Number 8",
];
// A real, more pronounced push magnitude than the old ball-only +/-3 nudge
// (which read as barely-there) - tuned to be clearly visible without
// implying real metres-per-second physics.
const SCRUM_PUSH_MAGNITUDE = 9;

// A lineout jumper is physically lifted by the two forwards bound
// immediately next to them in the line (front lifter + back lifter) - a
// stylized, formation-derived approximation (this engine has no real
// per-lifter identity data), not a simulated fact.
const LINEOUT_LIFT_NEIGHBORS = {
  "Hooker": ["Loosehead Prop", "Tighthead Prop"],
  "Loosehead Prop": ["Hooker", "Lock (4)"],
  "Tighthead Prop": ["Hooker", "Lock (4)"],
  "Lock (4)": ["Loosehead Prop", "Tighthead Prop"],
  "Lock (5)": ["Blindside Flanker", "Openside Flanker"],
  "Blindside Flanker": ["Lock (5)", "Openside Flanker"],
  "Openside Flanker": ["Lock (5)", "Blindside Flanker"],
  "Number 8": ["Openside Flanker", "Blindside Flanker"],
};

// Builds one real keyframe per phase the engine actually simulated for
// this drive (`CommentaryEvent.phases` - see its docstring in
// `commentary.py`): a real carrier, a real tackler, the real zone/side
// that phase advanced to. Shared by the generic/open-play case AND the
// try sequence's own build-up (a try is just a drive whose phases ended
// in a score, not a disconnected 3-keyframe shape of its own). Does NOT
// include the drive's own final/closing keyframe - callers append that.
function experimentalPhaseFrames(e, state) {
  const {homeName, awayName, homeLineup, awayLineup} = state;
  const frames = [];
  for (const ph of e.phases) {
    const synthetic = Object.assign({}, e, {
      zone: ph.zone, side: ph.side, team: ph.attacking_team,
      // A turnover phase genuinely flips who "has it" for formation
      // purposes - the rest of e's own tactical-tendency fields
      // (home/away attack shape etc.) stay real and unchanged.
      text: ph.kind === "turnover" ? "" : (e.text || ""),
    });
    const snap = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(synthetic, homeName, awayName, homeLineup, awayLineup));
    let ballAt = ballPosition(ph.zone, ph.side);
    const carrierKey = ph.carrier_position
      ? experimentalDotKey(ph.attacking_team === homeName, ph.carrier_position) : null;
    const tacklerKey = ph.tackler_position
      ? experimentalDotKey(ph.attacking_team !== homeName, ph.tackler_position) : null;
    if (ph.kind === "wide_attempt") {
      // A real wide/multi-pass phase (see `_credit_phase_continue`'s own
      // `passes >= 4` classification) - nudge the ball further out toward
      // the touchline than the carrier's own dot to suggest it was swung
      // wide before being carried in, not just handed off on the spot.
      const widen = ph.side === "left" ? -10 : ph.side === "right" ? 10 : 0;
      ballAt = {x: ballAt.x, y: clamp(ballAt.y + widen, PITCH_PLAY_MARGIN + PITCH_DOT_RADIUS, 100 - PITCH_PLAY_MARGIN - PITCH_DOT_RADIUS)};
    } else if (ph.kind === "turnover" && tacklerKey && snap[tacklerKey]) {
      ballAt = snap[tacklerKey];
    } else if (carrierKey && snap[carrierKey]) {
      ballAt = snap[carrierKey];
    }
    snap.ball = ballAt;
    // The defense visibly intervening: pull the real named tackler's dot
    // a genuine step toward the carrier/ball at the moment of contact -
    // on an ordinary tackle it's a partial close-in (contact, but the
    // attack keeps the ball); on a turnover phase the defender fully
    // arrives at the ball (they won it).
    if (tacklerKey && snap[tacklerKey] && carrierKey && snap[carrierKey]) {
      const tk = snap[tacklerKey];
      const ck = snap[carrierKey];
      const pull = ph.kind === "turnover" ? 1 : 0.55;
      snap[tacklerKey] = {x: tk.x + (ck.x - tk.x) * pull, y: tk.y + (ck.y - tk.y) * pull};
    }
    frames.push({positions: snap, duration: ph.kind === "turnover" ? 360 : 300});
  }
  return frames;
}

// Builds the ordered `{positions, duration_ms}[]` keyframe list for one
// revealed event - `positions` is a full dot-key -> {x,y} map (plus
// "ball"), same shape `state.targets` already expects, so each keyframe is
// just assigned straight into it as the sequence plays.
function experimentalBuildFrames(kind, e, state) {
  const {homeName, awayName, homeLineup, awayLineup} = state;
  const ballFinal = ballPosition(e.zone, e.side);
  const finalPositions = computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup);
  const finalMap = experimentalMapFromPositions(finalPositions);
  finalMap.ball = ballFinal;

  if (kind === "scrum") {
    const turnover = /win the scrum against the head|win it against the head/.test(e.text || "");
    // `e.team` is always whoever the engine actually credited this event
    // to - the attacking side on a clean win, the DEFENDING side on a
    // steal against the head (see `_resolve_scrum`'s own two `_event(...)`
    // call sites) - so it's already the real winner either way. The
    // put-in side (who actually fed it) is the other team only when a
    // steal happened.
    const winnerIsHome = e.team === homeName;
    const putInIsHome = turnover ? !winnerIsHome : winnerIsHome;
    const approach = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, {shapeScale: 0.25}));
    approach.ball = approach[experimentalDotKey(putInIsHome, "Scrum-half")] || ballFinal;
    const engage = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, {shapeScale: 1}));
    const scrumHalfKey = experimentalDotKey(putInIsHome, "Scrum-half");
    // The scrum-half still holds the ball at engagement - it hasn't been
    // fed into the tunnel yet, so the ball stays at their own dot, not
    // already parked in the middle of the pack.
    engage.ball = engage[scrumHalfKey] || ballFinal;
    const feed = Object.assign({}, engage);
    feed.ball = ballFinal; // the real "feed in" moment - ball enters the tunnel
    const push = Object.assign({}, engage);
    const pushShift = (winnerIsHome ? 1 : -1) * SCRUM_PUSH_MAGNITUDE;
    for (const posName of SCRUM_PACK_POSITIONS) {
      for (const isHomeFlag of [true, false]) {
        const key = experimentalDotKey(isHomeFlag, posName);
        if (push[key]) push[key] = {x: clamp(push[key].x + pushShift, 3, 147), y: push[key].y};
      }
    }
    push.ball = {x: clamp(ballFinal.x + pushShift, 3, 147), y: ballFinal.y};
    return [
      {positions: approach, duration: 380},
      {positions: engage, duration: 380},
      {positions: feed, duration: 300},
      {positions: push, duration: 420},
      {positions: finalMap, duration: 380},
    ];
  }

  if (kind === "lineout") {
    const approach = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, {shapeScale: 0.3}));
    const set = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, {shapeScale: 1}));
    // The thrower is always the Hooker on `e.team`'s side - `e.team` on a
    // lineout event is always the team originally awarded the throw-in
    // (unlike a scrum event, it never flips to the defending/stealing side
    // on a turnover - `_resolve_lineout` logs the turnover against
    // `defending` but leaves `e.team` as the attacker). Anchor the ball to
    // the thrower's own rendered touchline position during the approach/set
    // phases instead of the generic band-center `ballFinal`, so it visibly
    // comes in from the sideline rather than floating at the pitch's
    // generic side-anchor y.
    const throwerIsHome = e.team === homeName;
    const throwerKey = experimentalDotKey(throwerIsHome, "Hooker");
    approach.ball = approach[throwerKey] || ballFinal;
    set.ball = set[throwerKey] || ballFinal;
    const jumperName = experimentalFindJumperName(e.text);
    let jumperKey = null;
    // Default (no real steal-text naming a specific jumper - true for the
    // large majority of lineouts, which have no commentary line of their
    // own at all: a clean win or a "kick to the corner" penalty choice):
    // pick which of the 8 real jump positions goes up, seeded by this
    // event's own minute/team so it's stable on replay but genuinely
    // varies lineout to lineout - a stylized presentation choice (this
    // engine has no real per-lineout jump-target data to draw on), not
    // always the same hardcoded slot. User-reported edge case: minute+team
    // alone collide whenever the SAME team has two lineouts in the same
    // match-minute (not rare - `e.minute` is whole minutes, several events
    // can land in one), which previously picked the identical slot both
    // times - `state` persists across the whole match's event reveal, so a
    // running per-state counter guarantees a fresh seed every single
    // lineout regardless of any minute/team collision.
    state._lineoutSeedCounter = (state._lineoutSeedCounter || 0) + 1;
    const DEFAULT_JUMP_POSITIONS = Object.keys(LINEOUT_LIFT_NEIGHBORS);
    let jumperPosition = DEFAULT_JUMP_POSITIONS[
      Math.floor(seededRandom01(`lineout-jump|${e.minute}|${e.team}|${state._lineoutSeedCounter}`) * DEFAULT_JUMP_POSITIONS.length)
    ];
    let jumperIsHome = e.team === homeName;
    if (jumperName) {
      const hit = finalPositions.find(p => p.name === jumperName);
      if (hit) {
        jumperKey = experimentalDotKey(hit.isHome, hit.position);
        jumperPosition = hit.position;
        jumperIsHome = hit.isHome;
      }
    }
    if (!jumperKey) {
      jumperKey = experimentalDotKey(jumperIsHome, jumperPosition);
    }
    const leap = Object.assign({}, set);
    // LINEOUT_LIFT_MAGNITUDE matches SCRUM_PUSH_MAGNITUDE (9) - this
    // codebase's own established "clearly visible, not a shuffle" distance
    // (confirmed by the user as reading correctly for the scrum push). The
    // old 1.5-unit nudge was smaller than the jumper's own rendered dot
    // radius (3.2) - imperceptible as a lift, just a tiny wobble within the
    // line's own slot spacing (~1-2 units between adjacent jump positions).
    const LINEOUT_LIFT_MAGNITUDE = 9;
    const nudge = (jumperIsHome ? -1 : 1) * LINEOUT_LIFT_MAGNITUDE;
    if (leap[jumperKey]) {
      leap[jumperKey] = {x: leap[jumperKey].x, y: leap[jumperKey].y + nudge};
    }
    // The lift: the two forwards bound either side of the jumper in the
    // real line close in and drive upward with them, so the "lifting"
    // action reads as two players acting together, not one dot moving
    // alone. Moves each lifter by a fraction of the SAME nudge the jumper
    // got (not an interpolation toward the jumper's own post-lift absolute
    // position) - the two neighbors sit at a different base y than the
    // jumper (different slots in the line), so interpolating toward the
    // jumper's new position could overshoot and move a lifter MORE than
    // the jumper itself once the nudge got large enough to actually read
    // as a lift (confirmed via a direct coordinate trace: at the old small
    // nudge this went unnoticed, but blown up it visibly looked like the
    // lifters flew higher than the player being lifted). A plain
    // same-direction fraction of `nudge` is bounded by construction -
    // always smaller than the jumper's own move, regardless of how far
    // apart their formation slots start out.
    for (const lifterName of (LINEOUT_LIFT_NEIGHBORS[jumperPosition] || [])) {
      const lifterKey = experimentalDotKey(jumperIsHome, lifterName);
      const base = set[lifterKey];
      if (base) {
        leap[lifterKey] = {x: base.x, y: base.y + nudge * 0.4};
      }
    }
    // The ball itself must visibly travel TO the jumper at the peak of the
    // lift - the user's own reported bug: without this, `leap.ball` stayed
    // wherever `set.ball` left it (the thrower's own touchline position,
    // see above), so the ball never looked like it went to the lifted
    // player at all before the next keyframe snapped it to the generic
    // post-lineout zone/side position.
    if (leap[jumperKey]) {
      leap.ball = leap[jumperKey];
    }
    // The defending line contests too, not just the side that ends up
    // winning the ball - a real lineout is a two-sided lift, both jumpers
    // going up together, even though only one comes down with it. Mirror
    // the same lift mechanic for the opposing team's own jumper (picked the
    // same seeded way, keyed to the defending side so it's a different,
    // independent slot) at a smaller nudge, since they don't come away with
    // the catch.
    const defenderIsHome = !jumperIsHome;
    const defenderTeam = defenderIsHome ? homeName : awayName;
    const defendJumperPosition = DEFAULT_JUMP_POSITIONS[
      Math.floor(seededRandom01(`lineout-defend-jump|${e.minute}|${defenderTeam}`) * DEFAULT_JUMP_POSITIONS.length)
    ];
    const defendJumperKey = experimentalDotKey(defenderIsHome, defendJumperPosition);
    const defendNudge = (defenderIsHome ? -1 : 1) * LINEOUT_LIFT_MAGNITUDE * 0.6;
    if (leap[defendJumperKey]) {
      leap[defendJumperKey] = {x: leap[defendJumperKey].x, y: leap[defendJumperKey].y + defendNudge};
      for (const lifterName of (LINEOUT_LIFT_NEIGHBORS[defendJumperPosition] || [])) {
        const lifterKey = experimentalDotKey(defenderIsHome, lifterName);
        const base = set[lifterKey];
        if (base) {
          // Same bounded same-direction-fraction approach as the attacking
          // lift above - never overshoots the defending jumper's own move.
          leap[lifterKey] = {x: base.x, y: base.y + defendNudge * 0.4};
        }
      }
    }
    // No trailing `finalMap` keyframe here, unlike every other sequence
    // kind - the user's own explicit ask: the lineout motion should END the
    // moment the jumper catches the ball (ball in their hand, per the
    // `leap.ball` assignment above), then hand straight off to the next
    // event's own sequence, instead of adding one more frame that would
    // snap the ball back to `finalMap.ball` (the generic zone/side resting
    // position set once at the top of this function) - that snap-back was
    // exactly the "goes to the middle" bug the user reported a second time
    // after the first fix only corrected the `leap` keyframe itself.
    return [
      {positions: approach, duration: 420},
      {positions: set, duration: 420},
      {positions: leap, duration: 420},
    ];
  }

  if (kind === "penalty") {
    const cluster = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, {retreatScale: 0}));
    cluster.ball = ballFinal;
    const retreating = experimentalMapFromPositions(
      computeExperimentalPlayerPositions(e, homeName, awayName, homeLineup, awayLineup, {retreatScale: 0.6}));
    retreating.ball = ballFinal;
    return [
      {positions: cluster, duration: 380},
      {positions: retreating, duration: 460},
      {positions: finalMap, duration: 520},
    ];
  }

  if (kind === "kick") {
    // A conversion/penalty-goal attempt - the kicking team settles into the
    // same static "waiting on the kick" shape `computeExperimentalPlayerPositions`
    // already gives a `kickAttemptInfo` event (see that function), and the
    // ball itself genuinely travels the real kick trajectory
    // (`kickTrajectory`) to the real decided outcome - through the posts on
    // a success, wide on a miss - never an invented new roll.
    const info = kickAttemptInfo(e);
    const traj = kickTrajectory(e, info, homeName);
    const setup = Object.assign({}, finalMap);
    setup.ball = traj.kick;
    // Two flight waypoints (rise, then descend), not one - a single
    // midpoint still reads as a near-instant hop once the generic per-
    // frame lerp chases it; a real kick visibly rises then falls.
    const rise = Object.assign({}, finalMap);
    rise.ball = {
      x: traj.kick.x + (traj.end.x - traj.kick.x) * 0.35,
      y: traj.kick.y + (traj.end.y - traj.kick.y) * 0.35 - 7,
    };
    const fall = Object.assign({}, finalMap);
    fall.ball = {
      x: traj.kick.x + (traj.end.x - traj.kick.x) * 0.72,
      y: traj.kick.y + (traj.end.y - traj.kick.y) * 0.72 - 4,
    };
    const rest = Object.assign({}, finalMap);
    rest.ball = traj.end;
    return [
      {positions: setup, duration: 380},
      {positions: rise, duration: 260},
      {positions: fall, duration: 260},
      {positions: rest, duration: 420},
    ];
  }

  if (kind === "try") {
    const heroName = experimentalFindHeroName(e.text);
    const hero = heroName ? finalPositions.find(p => p.name === heroName) : null;
    if (!hero) return [{positions: finalMap, duration: EXPERIMENTAL_EVENT_INTERVAL_MS}];
    const heroKey = experimentalDotKey(hero.isHome, hero.position);
    const backXSign = hero.isHome ? -1 : 1;
    // `ballFinal` (from `ballPosition(e.zone, e.side)`) is NOT reliably the
    // real try-line - `e.zone` is one of only 5 coarse buckets
    // (home_tryline/home_22/midfield/away_22/away_tryline), and a real try
    // can genuinely be credited while the drive's last recorded zone is
    // still e.g. "away_22" (a break/counterattack try doesn't necessarily
    // advance the zone bucket all the way to the tryline bucket before the
    // engine scores it) - this was the actual root cause of some tries
    // visibly stopping short of the endzone, confirmed by tracing real
    // seeded matches. A try's real scoring line is simply whichever try
    // line the SCORER's own team attacks - always `away_tryline` for a
    // home scorer, `home_tryline` for an away scorer - independent of
    // which zone bucket the engine happened to log for this drive. Pushed
    // a further few units past that line into the real in-goal area (drawn
    // by `pitchFrameSvg`, see `ZONE_X.home_tryline`/`away_tryline`) so the
    // grounding keyframe visibly lands INSIDE the endzone, not merely on
    // its boundary line - doesn't need to be centered in it, just inside,
    // same bar `kickTrajectory`'s own central kicking target already
    // reliably clears every time.
    const inGoalDepth = 4;
    const tryLineX = hero.isHome
      ? clamp(ZONE_X.away_tryline + inGoalDepth, 2, 148)
      : clamp(ZONE_X.home_tryline - inGoalDepth, 2, 148);
    // The real build-up: every phase the engine actually simulated this
    // drive through (passing/breaking/turnovers-that-didn't-happen),
    // keeping all 30 players moving plausibly - not just the scorer's own
    // dot hopping between 2 fixed points while everyone else stands still.
    const buildup = (e.phases && e.phases.length) ? experimentalPhaseFrames(e, state) : [];
    // `finalMap` alone would leave the other 29 dots frozen at the exact
    // same spot across momentum/breaking/grounding (they only depend on
    // `e.zone`, which doesn't change) - the original "only the
    // ball-carrier moves" complaint. Shift the WHOLE scoring team back by
    // the same amount the hero is (support runners arriving from a bit
    // further back a moment earlier) and the defense back by a smaller
    // fraction (chasing, not perfectly in sync) - a stylized but genuinely
    // moving 30-player approximation, not just the hero's own dot.
    function experimentalTrySupportShift(xOffset) {
      const out = Object.assign({}, finalMap);
      for (const key of Object.keys(finalMap)) {
        if (key === "ball" || key === heroKey) continue;
        const isHomeKey = key.startsWith("h|");
        const factor = isHomeKey === hero.isHome ? 1 : 0.6;
        out[key] = {x: clamp(finalMap[key].x + xOffset * factor, 3, 147), y: finalMap[key].y};
      }
      return out;
    }
    const momentum = experimentalTrySupportShift(backXSign * 14);
    momentum[heroKey] = {x: clamp(tryLineX + backXSign * 14, 3, 147), y: hero.y};
    momentum.ball = momentum[heroKey];
    const breaking = experimentalTrySupportShift(backXSign * 6);
    breaking[heroKey] = {x: clamp(tryLineX + backXSign * 6, 3, 147), y: hero.y};
    breaking.ball = breaking[heroKey];
    const grounding = Object.assign({}, finalMap);
    grounding[heroKey] = {x: tryLineX, y: hero.y};
    grounding.ball = {x: tryLineX, y: hero.y};
    return [
      ...buildup,
      {positions: momentum, duration: 420},
      {positions: breaking, duration: 420},
      {positions: grounding, duration: 460},
      {positions: grounding, duration: 400},
    ];
  }

  // Generic/open-play drive, now grounded in the engine's own REAL
  // per-phase data (`CommentaryEvent.phases` - see its docstring in
  // `commentary.py`): rather than one flat hop to the drive's final
  // outcome, build one real keyframe per phase the engine actually
  // simulated - a real carrier, a real tackler, the real zone/side that
  // phase advanced to (`_resolve_phase`'s own `_advance_zone`/
  // `_advance_side` calls). This is what makes passing/defense-breaking/
  // turnovers visible between named set-piece/try moments, not invented
  // motion - every position below is the SAME `computeExperimentalPlayerPositions`
  // formation heuristic already used everywhere else on this screen, just
  // evaluated against each phase's own real zone/side/attacking-team
  // instead of only the drive's last one.
  if (e.phases && e.phases.length) {
    const frames = experimentalPhaseFrames(e, state);
    frames.push({positions: finalMap, duration: 420});
    return frames;
  }

  return [{positions: finalMap, duration: EXPERIMENTAL_EVENT_INTERVAL_MS}];
}

function experimentalScheduleSequence(state, frames) {
  for (const t of state.sequenceTimers || []) clearTimeout(t);
  state.sequenceTimers = [];
  let cumulative = 0;
  for (const frame of frames) {
    const timer = setTimeout(() => {
      state.targets = Object.assign({}, state.targets, frame.positions);
    }, cumulative);
    state.sequenceTimers.push(timer);
    cumulative += frame.duration;
  }
}

function experimentalApplyEvent(state, e) {
  if (!e.zone || !e.side) return;
  const kind = experimentalSequenceKind(e);
  const frames = experimentalBuildFrames(kind, e, state);
  experimentalScheduleSequence(state, frames);
  // Same green/red kick-trajectory decoration the main app's shared pitch
  // already draws (`pitchApplyEvent`) - this screen builds the exact same
  // kick frames via `experimentalBuildFrames` but, until now, never set
  // `extraMarkup` itself, so the dashed success/miss line never rendered
  // here even though `experimentalPaint` has always supported it.
  if (kind === "kick") {
    const info = kickAttemptInfo(e);
    const traj = kickTrajectory(e, info, state.homeName);
    state.extraMarkup = kickTrajectoryMarkup(traj, info.success);
  } else {
    state.extraMarkup = "";
  }
  const textEl = document.getElementById("experimental-3d-event-text");
  if (textEl) textEl.textContent = `${e.minute}' - ${e.text || ""}`;
}

// Instant, non-sequenced placement - only used to seed the very first
// revealed event before the match "starts" (nothing to animate from yet).
function experimentalSnapToEvent(state, e) {
  if (!e.zone || !e.side) return;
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
  const textEl = document.getElementById("experimental-3d-event-text");
  if (textEl) textEl.textContent = `${e.minute}' - ${e.text || ""}`;
}

function experimentalPaint(state, dotsGroup, colors) {
  if (!state.speedFactors) state.speedFactors = {};
  const now = (typeof performance !== "undefined" ? performance.now() : Date.now());
  for (const key of Object.keys(state.targets)) {
    const tgt = state.targets[key];
    const cur = state.current[key] || (state.current[key] = {x: tgt.x, y: tgt.y});
    const factor = key === "ball"
      ? EXPERIMENTAL_LERP_FACTOR
      : (state.speedFactors[key] || (state.speedFactors[key] = experimentalDotSpeedFactor(key)));
    cur.x += (tgt.x - cur.x) * factor;
    cur.y += (tgt.y - cur.y) * factor;
  }
  if (!dotsGroup) return;
  const offKeys = state.offKeys; // see `computeCardedOffKeys` - undefined on the experimental 3D screen, which doesn't track cards
  const playersHtml = state.dots.map(d => {
    const key = experimentalDotKey(d.isHome, d.position);
    if (offKeys && offKeys.has(key)) return ""; // currently sin-binned/sent off - no replacement takes this spot
    const pos = state.current[key];
    if (!pos) return "";
    // A small, slow, per-player idle wobble (distinct phase/amplitude per
    // dot, derived the same deterministic way as the speed factor) so a
    // player not currently chasing a new target still reads as a standing,
    // breathing athlete rather than a frozen marker - kept tiny on purpose,
    // this is flavor, not movement data.
    const wobbleSeed = experimentalDotSpeedFactor(key + "|wobble");
    const wx = Math.sin(now / 900 + wobbleSeed * 40) * 0.12;
    const wy = Math.cos(now / 1100 + wobbleSeed * 40) * 0.12;
    return playerDotMarkup({name: d.name, position: d.position, isHome: d.isHome, x: pos.x + wx, y: pos.y + wy}, colors);
  }).join("");
  const ballPos = state.current.ball;
  // `extraMarkup` is a small, static (non-animated) decoration tied to the
  // CURRENT event - today only the dashed kick-trajectory line (see
  // `pitchApplyEvent`/`pitchSnapToEvent` below, used by the main app's
  // shared live-match pitch). The experimental screen never sets this
  // field, so it's always `undefined` there and this is a true no-op for
  // that screen - same single paint function, no behavior change for it.
  dotsGroup.innerHTML = playersHtml + (ballPos ? ballDotMarkup(ballPos) : "") + (state.extraMarkup || "");
}

function renderExperimentalMatch(data) {
  stopExperimentalAnimation();
  const area = document.getElementById("experimental-3d-area");
  const colors = resolveTeamColors(data.home_name, data.away_name);
  // Same broadcast-style scoreboard + crowd-cheer sfx every other live
  // match screen already has (`renderLiveMatchState`/`pacedEventReveal`) -
  // this screen never went through that shared code path (it's a
  // standalone, instant-reveal, interval-ticked replay, built purely as a
  // dot-animation sandbox - see this function's own history), so it had
  // neither until now (user: "Ne skorbord var ne de ses var").
  area.innerHTML = `
    <div id="experimental-3d-sb-wrap"></div>
    <p class="muted" id="experimental-3d-event-text"></p>
    ${pitchSvgHtml("experimental-3d-pitch", "hof", colors)}`;
  const dotsGroup = document.getElementById("experimental-3d-pitch-dots");
  const sbWrapEl = document.getElementById("experimental-3d-sb-wrap");

  const allEvents = (data.events || []).filter(e => e.zone && e.side);
  const state = {
    homeName: data.home_name, awayName: data.away_name,
    homeLineup: data.home_lineup, awayLineup: data.away_lineup,
    dots: [
      ...data.home_lineup.map(slot => ({isHome: true, position: slot.position, name: slot.name})),
      ...data.away_lineup.map(slot => ({isHome: false, position: slot.position, name: slot.name})),
    ],
    events: allEvents,
    cursor: 0,
    current: {}, targets: {},
    eventTimer: null, rafId: null, sequenceTimers: [],
  };
  experimentalAnimState = state;

  const paintScoreboard = (cursor) => {
    const cfg = broadcastScoreboardCfgAtCursor(
      allEvents, cursor, data.home_name, data.away_name, data.home_short_code, data.away_short_code,
    );
    sbWrapEl.innerHTML = broadcastScoreboardHtml(cfg, "experimental-3d-sb");
  };

  if (state.events.length) {
    experimentalSnapToEvent(state, state.events[0]);
    for (const key of Object.keys(state.targets)) {
      state.current[key] = {x: state.targets[key].x, y: state.targets[key].y};
    }
    state.cursor = 1;
  }
  paintScoreboard(state.cursor);

  state.eventTimer = setInterval(() => {
    if (state.cursor >= state.events.length) {
      clearInterval(state.eventTimer);
      return;
    }
    experimentalApplyEvent(state, state.events[state.cursor]);
    if (shouldPlayCheer(state.events[state.cursor], data.home_advantage_for)) playCheerSound();
    state.cursor++;
    paintScoreboard(state.cursor);
  }, EXPERIMENTAL_EVENT_INTERVAL_MS);

  const loop = () => {
    experimentalPaint(state, dotsGroup, colors);
    state.rafId = requestAnimationFrame(loop);
  };
  loop();
}

async function startExperimentalMatch() {
  const area = document.getElementById("experimental-3d-area");
  document.getElementById("experimental-3d-restart-btn").textContent = "Restart test match";
  area.innerHTML = `<p class="muted">Running the test match...</p>`;
  try {
    const data = await api("/api/experimental/legends_vs_dreamteam", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({}),
    });
    renderExperimentalMatch(data);
  } catch (e) {
    showError(area, "Error: " + (e.message || e));
  }
}

async function startExperimentalLiveMatch() {
  const box = document.getElementById("experimental-3d-live-area");
  document.getElementById("experimental-3d-live-report").innerHTML = "";
  box.innerHTML = `<p class="muted">Starting the live-controlled match...</p>`;
  try {
    const state = await api("/api/experimental/legends_vs_dreamteam/live/start", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({}),
    });
    // "hof" (Rugby Hall of Fame) - this screen IS specifically the fixed
    // Hall of Fame Legends v World Rugby Dream Team exhibition, so the
    // pitch ad boards show that one real banner, not a generic/rotating
    // fallback (user-reported: previously showed every club league's name
    // cycling, which made no sense for a non-club exhibition match).
    renderLiveMatchState(state, null, "experimental-3d-live-area", undefined, "experimental-3d-live-report", true, "hof");
  } catch (e) {
    showError(box, "Error: " + (e.message || e));
  }
}

async function enterExperimental3dMode() {
  navTo("screen-experimental-3d", "Old Engine Demo", () => showScreen("screen-experimental-3d"));
  const restartBtn = document.getElementById("experimental-3d-restart-btn");
  restartBtn.textContent = "Start test match";
  restartBtn.onclick = startExperimentalMatch;
  document.getElementById("experimental-3d-live-restart-btn").onclick = startExperimentalLiveMatch;
  document.getElementById("experimental-3d-area").innerHTML =
    `<p class="muted">Click "Start test match" above to run the dot-animation test.</p>`;
}

