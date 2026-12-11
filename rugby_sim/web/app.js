// Clickable "what if" team builder - vanilla JS, no build step.
// Talks only to this project's own Flask API (rugby_sim/webapp.py), which
// wraps the real POOLS / get_all_legends / Player.rating_at / MatchEngine -
// nothing rugby-related is computed here, only rendered.

let POSITIONS = [];
let UNIONS = [];
let CLUB_LEAGUES = []; // [{key, name, clubs: [{code, name}]}]
// Barbarians/Lions/Pacific Islanders are real invitational sides (see
// `pool_builder.NON_RANKED_CODES`), never a real union with a real annual
// calendar - Season mode's `SeasonPlan` has no real tournament blocks to
// resolve for any of them, so they're excluded from that one mode's own
// nation picker (every other mode - Friendly/Draft/Tournament/Custom - can
// still use them normally).
const SEASON_INELIGIBLE_CODES = new Set(["BAR", "LIO", "PAC"]);
let LOGOS = {};         // code -> "/logos/CODE.png"
let NAME_TO_CODE = {};  // real nation name (incl. historical aliases) -> code
let TEAM_COLORS = {};   // code -> real primary jersey hex color (data/sources/team_colors.py)
let COMPETITION_LOGOS = {}; // competition code -> "/logos/comp_<code>.png" (data/sources/competition_logos.py)
let TROPHY_IMAGES = {}; // trophy catalog id -> "/logos/trophy_<id>.png" (data/sources/trophy_images.py) - a REAL trophy photo, not a crest

// Maps a tournament-type card / real-fixture key to the competition-logo
// code it should show (see `competition_logos.COMPETITION_LOGO_PAGES`) -
// historical replay modes reuse the same current-era federation logo as
// their modern counterpart (branding is far more stable than any one
// season - same simplification already used for historical team crests).
const COMPETITION_LOGO_CODE_BY_KEY = {
  six_nations: "six_nations", rugby_championship: "rugby_championship",
  nations_championship: "nations_championship", pacific_nations_cup: "pacific_nations_cup",
  autumn_nations_series: null, rugby_europe_championship: null,
  wc2027: "world_cup_2027", historical: "world_cup",
  historical_sn: "six_nations", historical_rc: "rugby_championship", custom: null,
};
// A `style="--card-logo:url(...)"` attribute for a `.card`'s blurred
// watermark background (see `.card::before` in style.css) - returns ""
// (no attribute, `--card-logo` falls through to its `none` default) when
// this key has no known real logo. `competitionLogoCodeForKey` is the
// shared lookup both this and `classicCompetitionLogoCode` (Classic
// Matches, which resolves by tournament+year instead of a card key) go
// through.
function competitionLogoCodeForKey(key) {
  return COMPETITION_LOGO_CODE_BY_KEY[key] || null;
}
function competitionLogoCardStyle(key) {
  const code = competitionLogoCodeForKey(key);
  const src = code ? COMPETITION_LOGOS[code] : null;
  return src ? ` style="--card-logo:url('${src}')"` : "";
}

// Shared status-message helpers: every mode (Friendly, Tournament, Draft,
// Season, live match substitution/swap, etc.) writes progress/result text
// into its own "status" element. setStatus() centralizes that so error text
// always gets the .status-error (red) class, and any normal/success text
// always clears it - otherwise a stale red error class could linger after a
// later successful action overwrote the same element's text.
function setStatus(el, message, isError) {
  if (!el) return;
  el.textContent = message;
  el.classList.toggle("status-error", !!isError);
}
function showError(el, message) {
  setStatus(el, message, true);
}

function logoCodeFor(codeOrName) {
  if (LOGOS[codeOrName]) return codeOrName;
  return NAME_TO_CODE[codeOrName] || null;
}

// Real primary jersey color for a team name/code (see
// `data/sources/team_colors.py`) - `fallback` for anything not a real,
// known union (a custom/mixed-pool/Legends team has no single real
// jersey, so there's nothing honest to look up).
function teamColorFor(codeOrName, fallback) {
  const code = (TEAM_COLORS[codeOrName] && codeOrName) || NAME_TO_CODE[codeOrName];
  return (code && TEAM_COLORS[code]) || fallback;
}

function hexToRgb(hex) {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "");
  return m ? m.slice(1).map(h => parseInt(h, 16)) : null;
}
function rgbToHex([r, g, b]) {
  return "#" + [r, g, b].map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("");
}
// Plain Euclidean RGB distance (0-441) - a rough but cheap "how different
// do these two colors look" check, not a perceptually-accurate model.
function colorDistance(hexA, hexB) {
  const a = hexToRgb(hexA), b = hexToRgb(hexB);
  if (!a || !b) return 999;
  return Math.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2);
}

// Two real unions can genuinely share a near-identical primary jersey color
// (e.g. Scotland's and France's navy) - on the pitch diagram that makes the
// two teams' dots indistinguishable. Real kit-clash rules exist in actual
// rugby (the away side changes), but this project has no "alternate/away
// jersey" data to fall back on honestly, so instead of inventing one: if
// the two resolved colors are too close to tell apart, nudge the AWAY
// team's color toward white or black (whichever is further from its own
// current shade) by a fixed, modest amount - still visibly "that team's
// color family," just distinguishable, and documented here as a display-only
// adjustment, never written back to `TEAM_COLORS`/the real data itself.
const CLASH_DISTANCE_THRESHOLD = 90;
const CLASH_SHIFT_AMOUNT = 0.45;
function resolveTeamColors(homeName, awayName) {
  const home = teamColorFor(homeName);
  let away = teamColorFor(awayName);
  if (home && away && colorDistance(home, away) < CLASH_DISTANCE_THRESHOLD) {
    const rgb = hexToRgb(away);
    const luminance = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255;
    const toward = luminance > 0.5 ? [0, 0, 0] : [255, 255, 255];
    away = rgbToHex(rgb.map((c, i) => c + (toward[i] - c) * CLASH_SHIFT_AMOUNT));
  }
  return {home, away};
}
// The World Rugby Dream Team isn't a real union, so it has no crest of
// its own - it shows the real World Rugby governing-body logo instead
// (fetched via the same `competition_logos.py` pipeline as Six Nations/
// Rugby Championship/World Cup, under the "world_rugby" code). Matched by
// a name PREFIX (not exact equality) since the drafted team's own display
// name is "World Rugby Dream Team <year>", not a fixed constant.
const DREAM_TEAM_DEFAULT_NAME = "World Rugby Dream Team";

function logoImgHtml(codeOrName, size) {
  size = size || 20;
  if (typeof codeOrName === "string" && (codeOrName === "World Rugby" || codeOrName.startsWith(DREAM_TEAM_DEFAULT_NAME))) {
    const src = COMPETITION_LOGOS.world_rugby;
    if (src) return `<img src="${src}" alt="" class="logo-img" style="width:${size}px;height:${size}px;object-fit:contain;vertical-align:middle;margin-right:4px">`;
  }
  const code = logoCodeFor(codeOrName);
  const src = code ? LOGOS[code] : null;
  if (!src) return `<span class="logo-ph" style="display:inline-block;width:${size}px"></span>`;
  return `<img src="${src}" alt="" class="logo-img" style="width:${size}px;height:${size}px;object-fit:contain;vertical-align:middle;margin-right:4px">`;
}
// Real rugbydata coverage is 2022-2026 (see README) - a dropdown of known-
// good seasons instead of a free-text field, so you're never guessing
// which years actually have data.
const SEASON_YEARS = ["2026", "2025", "2024", "2023", "2022"];
function seasonSelectHtml(id, selected) {
  selected = selected || "2026";
  return `<select id="${id}">` +
    SEASON_YEARS.map(y => `<option value="${y}" ${y === selected ? "selected" : ""}>${y}</option>`).join("") +
    `</select>`;
}

// Merges a freshly-loaded pool of players into an existing one, by real-
// person identity rather than object identity - loading the same union (or
// an overlapping historical squad) twice would otherwise add the exact same
// real player as two separate entries (each a distinct Player object/id
// server-side, since every `/api/pool/<code>`/historical-squad call builds
// fresh objects), showing up as a literal duplicate pick in any list. Keyed
// by name - same convention `build_union_pool` already uses server-side
// (see README) for the equivalent problem within one union's own pool.
function mergeUniquePlayers(existingPool, newPlayers) {
  const seen = new Set(existingPool.map(p => p.name));
  const added = newPlayers.filter(p => !seen.has(p.name));
  return existingPool.concat(added);
}

// ===================== Shared "sort by rating" control =====================
// One helper + one small toggle button, reused everywhere a list of
// players is shown for picking (TeamBuilder's candidate list and bench,
// the live match's bench, draft mode's remaining pool and protect/poach
// selects) instead of five separate ad-hoc sorts - see README.
function sortPlayersByRating(players, direction, field) {
  field = field || "fit";
  const sorted = players.slice().sort((a, b) => (a[field] || 0) - (b[field] || 0));
  if (direction === "desc") sorted.reverse();
  return sorted;
}

// Renders a tiny "Sort: Rating v/^" toggle button. `getDir`/`setDir` read
// and write wherever the caller is keeping its current direction (a plain
// variable, or a field on some state object) - `onChange` just re-renders.
function sortToggleHtml(id) {
  return `<button class="sort-toggle" id="${id}" type="button"></button>`;
}
function wireSortToggle(id, getDir, setDir, onChange) {
  const btn = document.getElementById(id);
  if (!btn) return;
  const paint = () => { btn.textContent = `Sort: Rating ${getDir() === "desc" ? "↓ high-to-low" : "↑ low-to-high"}`; };
  paint();
  btn.onclick = () => {
    setDir(getDir() === "desc" ? "asc" : "desc");
    paint();
    onChange();
  };
}

async function api(path, opts) {
  const res = await fetch(path, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "request failed");
  return data;
}

class TeamBuilder {
  constructor(side, opts) {
    opts = opts || {};
    this.side = side;
    this.mode = null;       // "nation" | "free" | "legends"
    this.pool = [];         // all players currently loaded, [{id,name,...}]
    this.slots = {};        // position value -> player id
    this.bench = new Set(); // player ids
    this.selectedPosition = null;
    this.teamId = null;
    this.title = opts.title || (side === "home" ? "Team A (home)" : side === "away" ? "Team B (away)" : side);
    this.fixedName = opts.fixedName || null; // if set, name field is pre-filled and locked
    if (this.fixedName) this.name = this.fixedName;
    this.fixedPool = opts.fixedPool || null; // if set, skip mode selection - draft from this exact squad
    if (this.fixedPool) { this.mode = "fixed"; this.pool = this.fixedPool; }
    // World Rugby Dream Team of the Year - a real honour, not a real
    // competing union, so it's only offered where the caller explicitly
    // opts in (Friendly, Draft, Custom Tournament - never Tournament/
    // Season mode, which simulate an actual real competition).
    this.allowDreamTeam = !!opts.allowDreamTeam;
    this.el = document.getElementById(`panel-${side}`);
    this.render();
  }

  usedIds() {
    return new Set(Object.values(this.slots));
  }

  render() {
    const title = this.title;
    const modeButtons = this.fixedPool
      ? `<span class="muted">Drafting from this exact historical squad (${this.pool.length} players).</span>`
      : `
      <button data-mode="nation" class="${this.mode === "nation" ? "active" : ""}">By nation</button>
      <button data-mode="club" class="${this.mode === "club" ? "active" : ""}">By club</button>
      <button data-mode="free" class="${this.mode === "free" ? "active" : ""}">Free pool</button>
      <button data-mode="legends" class="${this.mode === "legends" ? "active" : ""}">Legends (HoF)</button>
      <button data-mode="historical" class="${this.mode === "historical" ? "active" : ""}">Historical squad</button>
      ${this.allowDreamTeam ? `<button data-mode="dream_team" class="${this.mode === "dream_team" ? "active" : ""}">World Rugby Dream Team</button>` : ""}
      <button id="${this.side}-import-btn">Load saved team...</button>
      <input type="file" id="${this.side}-import-file" accept="application/json" style="display:none">`;
    this.el.innerHTML = `
      <h2>${title}</h2>
      <div class="row">${modeButtons}</div>
      <div id="${this.side}-mode-area"></div>
      <div class="row">
        <label class="muted">Team name: <input type="text" id="${this.side}-name" value="${this.name || ""}" ${this.fixedName ? "disabled" : ""}></label>
      </div>
      <div class="pitch" id="${this.side}-pitch"></div>
      <div class="candidates" id="${this.side}-candidates"></div>
      <div id="${this.side}-finish"></div>
    `;
    this.el.querySelectorAll("[data-mode]").forEach(btn => {
      btn.onclick = () => { this.mode = btn.dataset.mode; this.pool = []; this.render(); this.renderModeArea(); };
    });
    const importBtn = document.getElementById(`${this.side}-import-btn`);
    const importFile = document.getElementById(`${this.side}-import-file`);
    if (importBtn && importFile) {
    importBtn.onclick = () => importFile.click();
    importFile.onchange = async () => {
      const file = importFile.files[0];
      if (!file) return;
      try {
        const text = await file.text();
        const data = JSON.parse(text);
        const res = await api("/api/team/import", {
          method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
        });
        this.pool = res.pool;
        this.slots = res.slots;
        this.bench = new Set(res.bench);
        this.teamId = res.team_id;
        this.name = res.name;
        this.render();
        updateRunButton();
      } catch (e) {
        alert("Could not load team file: " + e.message);
      }
    };
    }
    this.renderModeArea();
    this.renderPitch();
    this.renderFinish();
  }

  renderModeArea() {
    const area = document.getElementById(`${this.side}-mode-area`);
    if (!area) return;
    if (this.mode === "nation") {
      area.innerHTML = `
        <div class="row">
          <span id="${this.side}-union-logo">${logoImgHtml(null, 28)}</span>
          <select id="${this.side}-union"></select>
          ${seasonSelectHtml(`${this.side}-season`)}
          <button id="${this.side}-random">Random</button>
          <button id="${this.side}-load">Load pool</button>
          <span class="muted" id="${this.side}-load-status"></span>
        </div>`;
      const sel = document.getElementById(`${this.side}-union`);
      sel.innerHTML = UNIONS.map(u => `<option value="${u.code}">${u.code} - ${u.name}</option>`).join("");
      const logoSpan = document.getElementById(`${this.side}-union-logo`);
      const updateLogo = () => { logoSpan.innerHTML = logoImgHtml(sel.value, 28); };
      sel.onchange = updateLogo;
      updateLogo();
      document.getElementById(`${this.side}-random`).onclick = () => {
        sel.selectedIndex = Math.floor(Math.random() * sel.options.length);
        const seasonSel = document.getElementById(`${this.side}-season`);
        seasonSel.selectedIndex = Math.floor(Math.random() * seasonSel.options.length);
        updateLogo();
      };
      document.getElementById(`${this.side}-load`).onclick = async () => {
        const code = sel.value, season = document.getElementById(`${this.side}-season`).value || "2026";
        const status = document.getElementById(`${this.side}-load-status`);
        setStatus(status, "loading (first time may hit the network)...");
        const players = await api(`/api/pool/${code}?season=${encodeURIComponent(season)}`);
        this.pool = players;
        this.name = this.name || sel.options[sel.selectedIndex].text.split(" - ")[1];
        document.getElementById(`${this.side}-name`).value = this.name;
        setStatus(status, `${players.length} players loaded.`);
      };
    } else if (this.mode === "club") {
      area.innerHTML = `
        <div class="row">
          <select id="${this.side}-club-league"></select>
          <select id="${this.side}-club"></select>
          <button id="${this.side}-club-random">Random</button>
          <button id="${this.side}-club-load">Load pool</button>
          <span class="muted" id="${this.side}-load-status"></span>
        </div>
        <p class="muted">Domestic club rugby (Premiership/Top 14/URC/Super Rugby Pacific) -
        real rugbydata-derived ratings, same pipeline as national pools.</p>`;
      const leagueSel = document.getElementById(`${this.side}-club-league`);
      const clubSel = document.getElementById(`${this.side}-club`);
      leagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
      const refreshClubs = () => {
        const league = CLUB_LEAGUES.find(l => l.key === leagueSel.value) || CLUB_LEAGUES[0];
        clubSel.innerHTML = (league ? league.clubs : []).map(c => `<option value="${c.code}">${c.name}</option>`).join("");
      };
      leagueSel.onchange = refreshClubs;
      refreshClubs();
      document.getElementById(`${this.side}-club-random`).onclick = () => {
        leagueSel.selectedIndex = Math.floor(Math.random() * leagueSel.options.length);
        refreshClubs();
        clubSel.selectedIndex = Math.floor(Math.random() * clubSel.options.length);
      };
      document.getElementById(`${this.side}-club-load`).onclick = async () => {
        const code = clubSel.value;
        const status = document.getElementById(`${this.side}-load-status`);
        setStatus(status, "loading (first time may hit the network)...");
        const players = await api(`/api/club_pool/${code}`);
        this.pool = players;
        this.name = this.name || clubSel.options[clubSel.selectedIndex].text;
        document.getElementById(`${this.side}-name`).value = this.name;
        setStatus(status, `${players.length} players loaded.`);
      };
    } else if (this.mode === "free") {
      area.innerHTML = `
        <div class="row muted">Click unions to merge their pools together:</div>
        <div class="row" id="${this.side}-union-list"></div>
        <div class="row">
          <label class="muted">Season: ${seasonSelectHtml(`${this.side}-season`)}</label>
          <span class="muted" id="${this.side}-load-status"></span>
        </div>`;
      const list = document.getElementById(`${this.side}-union-list`);
      list.innerHTML = UNIONS.map(u => `<button data-code="${u.code}">${logoImgHtml(u.code, 18)}${u.code}</button>`).join("");
      list.querySelectorAll("button").forEach(btn => {
        btn.onclick = async () => {
          const season = document.getElementById(`${this.side}-season`).value || "2026";
          const status = document.getElementById(`${this.side}-load-status`);
          setStatus(status, "loading...");
          const players = await api(`/api/pool/${btn.dataset.code}?season=${encodeURIComponent(season)}`);
          this.pool = mergeUniquePlayers(this.pool, players);
          btn.classList.add("active");
          setStatus(status, `${this.pool.length} players in the mix.`);
        };
      });
    } else if (this.mode === "legends") {
      area.innerHTML = `<div class="row"><button id="${this.side}-load-legends">Load Hall of Fame roster</button>
        <span class="muted" id="${this.side}-load-status"></span></div>`;
      document.getElementById(`${this.side}-load-legends`).onclick = async () => {
        const status = document.getElementById(`${this.side}-load-status`);
        setStatus(status, "loading (first time is network-heavy, ~190 pages - cached after)...");
        const players = await api("/api/legends");
        this.pool = players;
        setStatus(status, `${players.length} legends loaded.`);
      };
    } else if (this.mode === "historical") {
      area.innerHTML = `
        <div class="row muted">Mix in one or more real historical squads (World Cup or Six Nations):</div>
        <div class="row">
          <select id="${this.side}-hist-comp">
            <option value="rwc">Rugby World Cup (1995-2023)</option>
            <option value="sn">Six Nations Championship (2000-2021)</option>
            <option value="rc">Rugby Championship / Tri Nations (1996-2025)</option>
          </select>
          <select id="${this.side}-hist-year"></select>
          <select id="${this.side}-hist-team"><option>(load a year first)</option></select>
          <span id="${this.side}-hist-logo">${logoImgHtml(null, 24)}</span>
          <button id="${this.side}-hist-add">Add this squad</button>
          <span class="muted" id="${this.side}-hist-status"></span>
        </div>
        <p class="muted">Historical-year squads show that union's current crest - same logo
        across eras, see README (sourcing an exact historical-year logo per team isn't practical
        at this scale).</p>`;
      const compSel = document.getElementById(`${this.side}-hist-comp`);
      const yearSel = document.getElementById(`${this.side}-hist-year`);
      const teamSel = document.getElementById(`${this.side}-hist-team`);
      const histLogoSpan = document.getElementById(`${this.side}-hist-logo`);
      const status = document.getElementById(`${this.side}-hist-status`);
      let yearData = null; // {year, squads: {name: [players]}}

      const updateHistLogo = () => { histLogoSpan.innerHTML = logoImgHtml(teamSel.value, 24); };
      const loadYears = async () => {
        const res = await api(`${HISTORICAL_COMPETITION_API_PATHS[compSel.value]}/years`);
        yearSel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
        await loadYearData();
      };
      const loadYearData = async () => {
        const year = yearSel.value;
        setStatus(status, "loading real squads (first time is network-heavy - cached after)...");
        const res = await api(`${HISTORICAL_COMPETITION_API_PATHS[compSel.value]}/${year}`);
        yearData = res;
        const teamNames = Object.keys(res.squads).sort();
        teamSel.innerHTML = teamNames.map(n => `<option value="${n}">${n}</option>`).join("");
        setStatus(status, `${teamNames.length} teams loaded for ${year}.`);
        updateHistLogo();
      };
      compSel.onchange = loadYears;
      yearSel.onchange = loadYearData;
      teamSel.onchange = updateHistLogo;
      document.getElementById(`${this.side}-hist-add`).onclick = () => {
        if (!yearData) return;
        const squad = yearData.squads[teamSel.value] || [];
        this.pool = mergeUniquePlayers(this.pool, squad);
        setStatus(status, `${this.pool.length} players in the mix.`);
      };
      loadYears();
    } else if (this.mode === "dream_team") {
      area.innerHTML = `
        <div class="row">
          ${logoImgHtml("World Rugby", 24)}
          <select id="${this.side}-dt-year"></select>
          <button id="${this.side}-dt-load">Load Dream Team</button>
          <span class="muted" id="${this.side}-dt-status"></span>
        </div>
        <p class="muted">The real World Rugby Men's 15s Dream Team of the Year - a real honour,
        not a real competing union (that's why this option isn't offered in Tournament/Season mode).</p>`;
      const yearSel = document.getElementById(`${this.side}-dt-year`);
      const status = document.getElementById(`${this.side}-dt-status`);
      api("/api/dream_team/years").then(res => {
        yearSel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
      });
      document.getElementById(`${this.side}-dt-load`).onclick = async () => {
        const year = yearSel.value;
        setStatus(status, "loading (first time may hit the network)...");
        try {
          const players = await api(`/api/dream_team/${year}`);
          this.pool = players;
          this.name = this.name || `${DREAM_TEAM_DEFAULT_NAME} ${year}`;
          document.getElementById(`${this.side}-name`).value = this.name;
          setStatus(status, `${players.length} players loaded.`);
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      };
    } else {
      area.innerHTML = "";
    }
  }
  // (mode === "fixed": pool is pre-loaded in the constructor, nothing to render here)

  renderPitch() {
    const pitch = document.getElementById(`${this.side}-pitch`);
    if (!pitch) return;
    pitch.innerHTML = POSITIONS.map(pos => {
      const pid = this.slots[pos];
      const player = pid ? this.pool.find(p => p.id === pid) : null;
      const filled = player ? "filled" : "";
      const selected = this.selectedPosition === pos ? "selected" : "";
      const label = player ? `${player.name}` : "(empty)";
      return `<button class="slot ${filled} ${selected}" data-pos="${pos}"><span class="pos">${pos}</span>${label}</button>`;
    }).join("");
    pitch.querySelectorAll(".slot").forEach(btn => {
      btn.onclick = () => this.pickPosition(btn.dataset.pos);
    });
  }

  async pickPosition(pos) {
    if (!this.pool.length) { alert("Load a pool first."); return; }
    this.selectedPosition = pos;
    this.renderPitch();
    const used = this.usedIds();
    const currentId = this.slots[pos];
    // Exclude bench picks too - without this, a player already sent to the
    // bench could still be clicked into a starting slot, putting the same
    // person in the squad twice (bench *and* starting XV). Also exclude by
    // NAME, not just id: a Wikipedia/historical-sourced pool can contain
    // the same real person twice under two different ids, one per "twin"
    // position (see `wikipedia_squad.with_twin_position_duplicates` -
    // e.g. a real winger with no recorded left/right split) - without
    // this, nothing stopped drafting that one real person into two
    // different starting slots at once, only ever caught too late, at
    // Save time, by the server's own "named in multiple positions" check.
    const usedNamesElsewhere = new Set(
      this.pool
        .filter(p => (used.has(p.id) || this.bench.has(p.id)) && p.id !== currentId)
        .map(p => p.name)
    );
    const available = this.pool.filter(p =>
      ((!used.has(p.id) && !this.bench.has(p.id)) || currentId === p.id) &&
      !usedNamesElsewhere.has(p.name)
    );
    const ranked = await api("/api/rank", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({player_ids: available.map(p => p.id), position: pos}),
    });
    this._candidateSortDir = this._candidateSortDir || "desc";
    this._lastRanked = ranked;
    this._renderCandidateList(pos);
  }

  _renderCandidateList(pos) {
    const ranked = sortPlayersByRating(this._lastRanked, this._candidateSortDir, "fit");
    const box = document.getElementById(`${this.side}-candidates`);
    box.innerHTML = `<div class="row"><div class="muted">Top candidates for ${pos} (click to assign):</div>${sortToggleHtml(`${this.side}-candidates-sort`)}</div>` +
      ranked.slice(0, 15).map(p => `
        <div class="candidate" data-id="${p.id}">
          <span>${p.name} (${p.nation}${p.era ? ", " + p.era : ""}) - natural: ${p.natural_position}</span>
          <span class="fit">${p.fit.toFixed(1)}</span>
        </div>`).join("");
    wireSortToggle(`${this.side}-candidates-sort`,
      () => this._candidateSortDir, (d) => { this._candidateSortDir = d; },
      () => this._renderCandidateList(pos));
    box.querySelectorAll(".candidate").forEach(row => {
      row.onclick = () => {
        this.slots[pos] = parseInt(row.dataset.id, 10);
        this.selectedPosition = null;
        document.getElementById(`${this.side}-candidates`).innerHTML = "";
        this.renderPitch();
        this.renderFinish();
      };
    });
  }

  renderFinish() {
    const box = document.getElementById(`${this.side}-finish`);
    if (!box) return;
    const filledCount = Object.keys(this.slots).length;
    if (filledCount < POSITIONS.length) {
      box.innerHTML = `<p class="muted">${filledCount}/${POSITIONS.length} positions filled.</p>`;
      return;
    }
    const starterIds = new Set(Object.values(this.slots));
    // Excludes by NAME too, not just id - a starter's own "twin position"
    // duplicate (same real person, a different id/natural_position - see
    // `wikipedia_squad.with_twin_position_duplicates`) must not be
    // offerable for the bench, or the same real person could end up
    // fielded in the starting XV AND on the bench at once.
    const starterNames = new Set(
      Object.values(this.slots).map(id => this.pool.find(p => p.id === id)?.name).filter(Boolean)
    );
    this._benchSortDir = this._benchSortDir || "desc";
    const benchPool = sortPlayersByRating(
      this.pool.filter(p => !starterIds.has(p.id) && !starterNames.has(p.name)), this._benchSortDir, "natural_fit");
    // This list is built client-side (not routed through /api/rank), so it
    // needs its own dedup: a real player's "twin position" duplicate (same
    // name, different id/natural_position) must only ever show up once in
    // the bench picker - keep the highest natural_fit copy per name.
    const seenBenchNames = new Set();
    const benchCandidates = [];
    for (const p of benchPool) {
      if (seenBenchNames.has(p.name)) continue;
      seenBenchNames.add(p.name);
      benchCandidates.push(p);
    }
    box.innerHTML = `
      <div class="row">
        <label class="muted">Captain:
          <select id="${this.side}-captain">
            ${Object.entries(this.slots).map(([pos, pid]) => {
              const p = this.pool.find(pp => pp.id === pid);
              return `<option value="${pid}">${p.name} (${pos})</option>`;
            }).join("")}
          </select>
        </label>
      </div>
      <div class="row"><div class="muted">Bench (optional, click up to 8, sorted by natural-position rating):</div>${sortToggleHtml(`${this.side}-bench-sort`)}</div>
      <div class="row" id="${this.side}-bench-list">
        ${benchCandidates.slice(0, 40).map(p =>
          `<button data-id="${p.id}" class="${this.bench.has(p.id) ? "active" : ""}">${p.name} (${p.natural_fit.toFixed(1)})</button>`
        ).join("")}
      </div>
      <div class="row">
        <button id="${this.side}-save">Save team</button>
        ${this.teamId ? `<button id="${this.side}-export">Download as file</button>` : ""}
        <span class="muted" id="${this.side}-save-status"></span>
      </div>`;
    if (this.teamId) {
      document.getElementById(`${this.side}-export`).onclick = async () => {
        const data = await api(`/api/team/${this.teamId}/export`);
        const blob = new Blob([JSON.stringify(data, null, 2)], {type: "application/json"});
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${(this.name || "team").replace(/[^A-Za-z0-9]+/g, "_")}.json`;
        a.click();
        URL.revokeObjectURL(url);
      };
    }
    wireSortToggle(`${this.side}-bench-sort`,
      () => this._benchSortDir, (d) => { this._benchSortDir = d; },
      () => this.renderFinish());
    document.getElementById(`${this.side}-bench-list`).querySelectorAll("button").forEach(btn => {
      // Toggle in place rather than calling renderFinish() again - a full
      // re-render would wipe the captain <select>'s current choice and any
      // "Saved" status text, which made it look like saving had silently
      // failed when really it just hadn't been (re-)clicked yet.
      btn.onclick = () => {
        const id = parseInt(btn.dataset.id, 10);
        if (this.bench.has(id)) {
          this.bench.delete(id);
          btn.classList.remove("active");
        } else if (this.bench.size < 8) {
          this.bench.add(id);
          btn.classList.add("active");
        }
        this.teamId = null; // bench changed - needs re-saving before it counts
        document.getElementById(`${this.side}-save-status`).textContent =
          "Bench changed - click Save team again.";
        updateRunButton();
      };
    });
    document.getElementById(`${this.side}-save`).onclick = async () => {
      this.name = document.getElementById(`${this.side}-name`).value || (this.side === "home" ? "Home" : "Away");
      const captain = parseInt(document.getElementById(`${this.side}-captain`).value, 10);
      const status = document.getElementById(`${this.side}-save-status`);
      setStatus(status, "saving...");
      try {
        const res = await api("/api/team", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            name: this.name, slots: this.slots, captain,
            bench: Array.from(this.bench),
          }),
        });
        this.teamId = res.team_id;
        setStatus(status, res.problems.length ? `Saved with issues: ${res.problems.join("; ")}` : "Saved - ready to play.");
        updateRunButton();
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  }
}

// A Human side gets the full `TeamBuilder` (position-by-position drafting);
// an AI-controlled side should never have its roster hand-picked by the
// user at all (the AI "manages everything on its own side," including its
// own squad, not just in-match tactics/subs/penalty calls) - this is the
// equivalent for a single Friendly match of Tournament mode's own
// `renderSquadPicker` (pick a union+season, or Legends, then auto-draft a
// best XV from it), just resolved immediately via `/api/team/auto`/
// `/api/team/auto_from_ids` instead of Tournament's per-match-redraft
// `squadPlayerIds` deferral - a single friendly isn't a multi-match
// tournament, so there's nothing to defer. Duck-types the same
// `{teamId, name}` shape `TeamBuilder` exposes, so `homeBuilder`/
// `awayBuilder` stay interchangeable everywhere else (`run-match`,
// `mc-run`, `updateRunButton`) regardless of which one produced them.
class AutoDraftSidePanel {
  constructor(side, opts) {
    opts = opts || {};
    this.side = side;
    this.title = opts.title || (side === "home" ? "Team A (home)" : "Team B (away)");
    this.teamId = null;
    this.name = null;
    this.el = document.getElementById(`panel-${side}`);
    this.render();
  }

  render() {
    this.el.innerHTML = `
      <h3>${this.title} <span class="muted">(AI-controlled)</span></h3>
      <p class="muted" style="margin:4px 0 10px">Auto-drafts its own best XV from a pool you pick - no position-by-position
        drafting, and it manages its own tactics/substitutions/penalty decisions in the match.</p>
      <div class="row">
        <label><input type="checkbox" class="ad-legends"> Legends (Hall of Fame) instead</label>
      </div>
      <div class="row ad-union-row">
        <select class="ad-union">${UNIONS.map(u => `<option value="${u.code}">${u.code} - ${u.name}</option>`).join("")}</select>
        ${seasonSelectHtml("", "2026").replace('<select id="">', '<select class="ad-season">')}
      </div>
      <div class="row">
        <button class="ad-go">Auto-draft XV</button>
        <span class="muted ad-status"></span>
      </div>`;
    const legendsCb = this.el.querySelector(".ad-legends");
    const unionRow = this.el.querySelector(".ad-union-row");
    const unionSel = this.el.querySelector(".ad-union");
    const seasonSel = this.el.querySelector(".ad-season");
    const status = this.el.querySelector(".ad-status");
    legendsCb.onchange = () => { unionRow.style.display = legendsCb.checked ? "none" : ""; };
    this.el.querySelector(".ad-go").onclick = async () => {
      setStatus(status, "auto-drafting...");
      try {
        let res;
        if (legendsCb.checked) {
          const players = await api("/api/legends");
          res = await api("/api/team/auto_from_ids", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name: `${this.title} (Legends)`, player_ids: players.map(p => p.id), code: "LEG"}),
          });
        } else {
          res = await api("/api/team/auto", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name: unionSel.options[unionSel.selectedIndex].text.split(" - ")[1], code: unionSel.value, season: seasonSel.value}),
          });
        }
        this.teamId = res.team_id;
        this.name = res.name;
        setStatus(status, res.problems.length ? `Auto-drafted with issues: ${res.problems.join("; ")}` : "Auto-drafted - ready to play.");
        updateRunButton();
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  }
}

function updateRunButton() {
  const btn = document.getElementById("run-match");
  const ready = homeBuilder.teamId && awayBuilder.teamId;
  btn.disabled = !ready;
  const mcBtn = document.getElementById("mc-run");
  if (mcBtn) mcBtn.disabled = !ready;
  const hint = document.getElementById("run-hint");
  if (ready) {
    setStatus(hint, "");
  } else {
    const missing = [];
    if (!homeBuilder.teamId) missing.push("Team A");
    if (!awayBuilder.teamId) missing.push("Team B");
    showError(hint, `Click "Save team" on ${missing.join(" and ")} first.`);
  }
  updateTournamentRunHint();
}

let homeBuilder, awayBuilder;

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
  document.getElementById("friendly-home-control").value = "human";
  document.getElementById("friendly-away-control").value = "human";
  renderFriendlySidePanel("home");
  renderFriendlySidePanel("away");
  document.getElementById("report").innerHTML = "";
  document.getElementById("live-match-area").innerHTML = "";
  document.getElementById("mc-report").innerHTML = "";
  const setupEl = document.getElementById("friendly-setup");
  if (setupEl) setupEl.classList.remove("hidden");
}

async function enterFriendlyMode() {
  navTo("screen-friendly", "Friendly match", () => {
    showScreen("screen-friendly");
    resetFriendlyScreen();
  });
  randomizeBackground();
  if (friendlyInitialized) return;
  friendlyInitialized = true;

  document.getElementById("friendly-home-control").onchange = () => renderFriendlySidePanel("home");
  document.getElementById("friendly-away-control").onchange = () => renderFriendlySidePanel("away");

  document.getElementById("mc-run").onclick = async () => {
    const status = document.getElementById("mc-status");
    const n = parseInt(document.getElementById("mc-runs").value, 10) || 100;
    setStatus(status, `simulating ${n} matches...`);
    document.getElementById("mc-report").innerHTML = "";
    try {
      const data = await api("/api/match/monte_carlo", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({home_team_id: homeBuilder.teamId, away_team_id: awayBuilder.teamId, n}),
      });
      const mcBox = document.getElementById("mc-report");
      mcBox.innerHTML = monteCarloReportHtml(data, homeBuilder.name, awayBuilder.name);
      wireCollapsibles(mcBox);
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

async function enterTournamentMode() {
  navTo("screen-tournament", "Tournament mode", () => {
    showScreen("screen-tournament");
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
  } catch (e) {
    LOGOS = {}; NAME_TO_CODE = {}; TEAM_COLORS = {}; // visual nicety, never blocks the app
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
  setupBackgroundPhoto(); // fire-and-forget, a visual nicety, never blocks boot
  updateClassicMatchCount(); // fire-and-forget, a label nicety, never blocks boot

  navReset();
  applyNiceGridColumns(document.getElementById("mode-select-cards"), 6);
  document.getElementById("mode-friendly").onclick = enterFriendlyMode;
  document.getElementById("mode-tournament").onclick = enterTournamentMode;
  document.getElementById("mode-draft").onclick = enterDraftMode;
  document.getElementById("mode-season").onclick = enterSeasonMode;
  document.getElementById("mode-classic-matches").onclick = enterClassicMatchesMode;
  document.getElementById("mode-extras").onclick = enterExtrasMode;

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
      await startLiveMatch(
        homeBuilder.teamId, awayBuilder.teamId, seed, "live-match-area", allowSubsFor, undefined, undefined,
        decisionTeams,
      );
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

// ===================== Live (pausable) single match =====================

async function startLiveMatch(homeTeamId, awayTeamId, seed, boxId, allowSubsFor, reportTargetId, tactics, decisionTeams) {
  const state = await api("/api/match/live/start", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      home_team_id: homeTeamId, away_team_id: awayTeamId, seed, tactics, decision_teams: decisionTeams,
      pre_match: true, // see `renderPreMatchScreen` - every mode gets a real kickoff screen now
    }),
  });
  renderLiveMatchState(state, undefined, boxId, allowSubsFor, reportTargetId);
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
// `live_rating` (new) is a third, distinct number: the player's own static
// `natural_fit` run through the engine's real current fatigue/form state
// (see `MatchEngine.live_rating_for`) - "how are they actually playing right
// now", not their condition % and not their season-long baseline. Bench
// players don't get one (see `_bench_json`'s docstring in webapp.py), so the
// bench text below stays fit/condition only.
function liveLineupTable(side, lineup, bench, allowSubs) {
  const rows = lineup.map(p => `
    <tr><td>${p.position}</td><td>${p.name}</td><td>${p.natural_fit.toFixed(1)}</td><td>${p.condition.toFixed(0)}</td><td>${p.live_rating.toFixed(1)}</td>
    <td>${allowSubs ? `<button class="live-sub-btn" data-side="${side}" data-pos="${p.position}">Substitute...</button>
      <button class="live-swap-btn" data-side="${side}" data-pos="${p.position}">Swap positions...</button>` : ""}</td></tr>
  `).join("");
  const sortedBench = sortPlayersByRating(bench, liveBenchSortDir, "natural_fit");
  const benchText = sortedBench.map(p => `${p.name} (fit ${p.natural_fit.toFixed(1)}, condition ${p.condition.toFixed(0)})`).join(", ") || "(none left)";
  return `<table class="stats"><tr><th>Position</th><th>Player</th><th>Fit</th><th>Condition</th><th>Live rating</th><th></th></tr>${rows}</table>
    <p class="muted">Bench (by natural-position rating): ${benchText}</p>`;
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

function renderPreMatchScreen(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview) {
  const boxKey = boxId || "live-match-area";
  const box = document.getElementById(boxKey);
  const showHome = allowSubsFor === undefined || allowSubsFor === null || allowSubsFor === "home";
  const showAway = allowSubsFor === undefined || allowSubsFor === null || allowSubsFor === "away";
  box.innerHTML = `
    <h3>${state.home.name} v ${state.away.name}</h3>
    <p class="muted">Set tactics for the side(s) you control, then kick off - or simulate the
      whole match instantly without watching it live.</p>
    <div class="row" style="align-items:flex-start; flex-wrap:wrap; gap:14px;">
      ${showHome ? `<div>${tacticsPickerHtml("prematch-home", state.home.name)}${favoredPlayerPickerHtml("prematch-home", state.home.lineup)}</div>` : ""}
      ${showAway ? `<div>${tacticsPickerHtml("prematch-away", state.away.name)}${favoredPlayerPickerHtml("prematch-away", state.away.lineup)}</div>` : ""}
    </div>
    <div class="row">
      <button id="prematch-start">Start match</button>
      <button id="prematch-simulate">Simulate match</button>
      <span class="muted" id="prematch-status"></span>
    </div>`;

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
    setStatus(status, "kicking off...");
    try {
      await applyPreMatchTactics();
      const next = await api(`/api/match/live/${state.session_id}/continue`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
      });
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  document.getElementById("prematch-simulate").onclick = async () => {
    const status = document.getElementById("prematch-status");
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
      renderLiveMatchState(current, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

function renderLiveMatchState(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview) {
  if (isPreKickoffState(state)) {
    renderPreMatchScreen(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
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
  // Team management (tactics + substitutions): both teams side by side,
  // names aligned in one header row - a single clickable/expandable
  // section instead of an always-visible "Tactics" block followed
  // separately by an always-visible lineup/bench row, so neither pushes
  // the live pitch/events out of view until the user actually wants it
  // (same collapsible convention "Live stats"/"Monte Carlo preview"
  // already use, now applied consistently to every secondary panel here).
  const teamManagementHtml = `
    <div class="team-mgmt-cols team-mgmt-names">
      <div><h4>${logoImgHtml(state.home.name, 32)}${state.home.name}</h4></div>
      <div><h4>${logoImgHtml(state.away.name, 32)}${state.away.name}</h4></div>
    </div>
    <div class="team-mgmt-cols">
      <div>${homeSubsAllowed ? `
        ${tacticsPickerHtml(`${playbackId}-tac-home`, state.home.name)}
        ${favoredPlayerPickerHtml(`${playbackId}-tac-home`, state.home.lineup)}
        <div class="row">
          <button class="live-apply-tactics-btn" data-side="home">Apply tactics</button>
          <span class="muted" id="${playbackId}-tac-home-status"></span>
        </div>` : aiControlledPanelHtml(state.home.name)}</div>
      <div>${awaySubsAllowed ? `
        ${tacticsPickerHtml(`${playbackId}-tac-away`, state.away.name)}
        ${favoredPlayerPickerHtml(`${playbackId}-tac-away`, state.away.lineup)}
        <div class="row">
          <button class="live-apply-tactics-btn" data-side="away">Apply tactics</button>
          <span class="muted" id="${playbackId}-tac-away-status"></span>
        </div>` : aiControlledPanelHtml(state.away.name)}</div>
    </div>
    <div class="row">
      ${sortToggleHtml("live-bench-sort")}
    </div>
    <div id="live-sub-picker"></div>
    <div class="team-mgmt-cols">
      <div>${liveLineupTable("home", state.home.lineup, state.home.bench, homeSubsAllowed)}</div>
      <div>${liveLineupTable("away", state.away.lineup, state.away.bench, awaySubsAllowed)}</div>
    </div>`;

  // FM style: the 3 clickable tabs (Live stats / Team management / Monte
  // Carlo preview) sit right under the playback controls, BEFORE the
  // pitch+event-log row - previously they were the very last thing in the
  // box, after the (potentially long, scrolling) event log, so reaching
  // them meant scrolling past the whole match first (user-reported: "altta
  // kalıyor ve insanın pek kullanası gelmiyor"). Only Monte Carlo
  // preview's own expanded body is allowed to run long/scroll on its own -
  // the tab ROW itself is always immediately reachable now.
  box.innerHTML = `
    <h3>Live match - paused at ${state.minute}'</h3>
    <div id="scoreline">${state.scoreline}</div>
    ${playbackControlsHtml(playbackId, false)}
    ${tabGroupHtml(`${playbackId}-tabs`, [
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
    </div>
    <div class="live-main-row">
      <div class="live-pitch-col">
        ${zoneBarHtml(`${playbackId}-zonebar`)}
        ${pitchSvgHtml(`${playbackId}-pitch`)}
      </div>
      <div class="live-events-col">
        <div id="${playbackId}-events" class="events"></div>
      </div>
    </div>`;

  const eventsEl = document.getElementById(`${playbackId}-events`);
  const scorelineEl = document.getElementById("scoreline");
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
          renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      };
    });
  };
  const reveal = startPacedReveal(playbackId, eventsEl, state.events, startAt, undefined, showPendingPenalty, (h, a) => {
    if (scorelineEl) scorelineEl.textContent = `${state.home.name} ${h} - ${a} ${state.away.name}`;
  }, state.home_advantage_for, {
    homeName: state.home.name, awayName: state.away.name,
    home: state.home.lineup, away: state.away.lineup,
  });
  wirePlaybackControls(playbackId, reveal);
  liveRevealProgress[boxKey].shown = state.events.length;
  wireTabGroups(box);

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
        renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  });

  wireSortToggle("live-bench-sort", () => liveBenchSortDir, (d) => { liveBenchSortDir = d; },
    () => renderLiveMatchState(state, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview));

  box.querySelectorAll(".live-sub-btn").forEach(btn => {
    btn.onclick = () => renderLiveSubPicker(state, btn.dataset.side, btn.dataset.pos, boxId, onFinished, allowSubsFor, reportTargetId);
  });
  box.querySelectorAll(".live-swap-btn").forEach(btn => {
    btn.onclick = () => handleSwapClick(state, btn.dataset.side, btn.dataset.pos, boxId, onFinished, allowSubsFor, reportTargetId);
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

  const continueBtn = document.getElementById("live-continue");
  continueBtn.onclick = async () => {
    const status = document.getElementById("live-status");
    setStatus(status, "resuming...");
    try {
      const next = await api(`/api/match/live/${state.session_id}/continue`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
      });
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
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
  // interesting" to happen first.
  document.getElementById("live-auto-to-sub").onclick = async () => {
    const status = document.getElementById("live-status");
    setStatus(status, "advancing to the next substitution point...");
    try {
      const next = await api(`/api/match/live/${state.session_id}/continue`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: "{}",
      });
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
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
    let current = state;
    let guard = 0;
    try {
      while (!current.finished && guard < 2000) {
        guard += 1;
        setStatus(status, "skipping to the end of the match...");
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
      renderLiveMatchState(current, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

// Like draft mode's depth chart / `/api/rank`, the bench picker shows each
// candidate's OWN natural position plus their fit rating AT THE SPECIFIC
// POSITION being substituted into (never the same number) - computed
// server-side via `/api/rank` (`Player.rating_at`), not duplicated in JS.
async function renderLiveSubPicker(state, side, position, boxId, onFinished, allowSubsFor, reportTargetId) {
  const picker = document.getElementById("live-sub-picker");
  const bench = state[side].bench;
  if (!bench.length) {
    picker.innerHTML = `<p class="muted">No bench players left for ${state[side].name}.</p>`;
    return;
  }
  picker.innerHTML = `<p class="muted">Loading fit ratings...</p>`;
  let ranked;
  try {
    ranked = await api("/api/rank", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({player_ids: bench.map(p => p.id), position}),
    });
  } catch (e) {
    picker.innerHTML = `<p class="muted">Could not load fit ratings: ${e.message}</p>`;
    return;
  }
  const sorted = liveBenchSortDir === "desc"
    ? [...ranked].sort((a, b) => b.fit - a.fit)
    : [...ranked].sort((a, b) => a.fit - b.fit);
  // `/api/rank` only returns fit (it's a pure position-fit lookup, reused
  // from draft mode) - condition is live in-match stamina the bench list
  // already carries (`_bench_json`), so it's merged in here by id rather
  // than duplicated into `/api/rank` itself.
  const conditionById = new Map(bench.map(p => [p.id, p.condition]));
  picker.innerHTML = `
    <div class="row">
      <span class="muted">Bring on for ${state[side].name} at ${position} (name, natural position, fit at ${position}, condition):</span>
      ${sortToggleHtml("live-sub-picker-sort")}
    </div>
    <div class="row">
      ${sorted.map(p => `<button class="live-sub-pick" data-id="${p.id}">${p.name} (${p.natural_position}) - fit ${p.fit.toFixed(1)}, condition ${(conditionById.get(p.id) ?? 100).toFixed(0)}</button>`).join("")}
    </div>`;
  wireSortToggle("live-sub-picker-sort", () => liveBenchSortDir, (d) => { liveBenchSortDir = d; },
    () => renderLiveSubPicker(state, side, position, boxId, onFinished, allowSubsFor, reportTargetId));
  picker.querySelectorAll(".live-sub-pick").forEach(btn => {
    btn.onclick = async () => {
      try {
        const next = await api(`/api/match/live/${state.session_id}/substitute`, {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({team: side, position, bench_player_id: parseInt(btn.dataset.id, 10)}),
        });
        renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
      } catch (e) {
        alert("Could not make that substitution: " + e.message);
      }
    };
  });
}

// First click on a "Swap positions..." button remembers that on-field
// player; a second click (same side, different position) performs the
// actual swap via `/api/match/live/<id>/swap`. Clicking the SAME position
// again cancels the pending swap, and picking a position on the OTHER side
// restarts the pending swap on that side instead (a swap is always within
// one team, same as the real rugby mechanic this models).
function handleSwapClick(state, side, position, boxId, onFinished, allowSubsFor, reportTargetId) {
  const picker = document.getElementById("live-sub-picker");
  if (!pendingSwap || pendingSwap.side !== side) {
    pendingSwap = {side, position};
    picker.innerHTML = `<p class="muted">Swap ${position} with which other on-field position for ${state[side].name}? Click "Swap positions..." on the other player.</p>`;
    return;
  }
  if (pendingSwap.position === position) {
    pendingSwap = null;
    picker.innerHTML = "";
    return;
  }
  const positionA = pendingSwap.position;
  const positionB = position;
  pendingSwap = null;
  (async () => {
    try {
      const next = await api(`/api/match/live/${state.session_id}/swap`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({team: side, position_a: positionA, position_b: positionB}),
      });
      renderLiveMatchState(next, onFinished, boxId, allowSubsFor, reportTargetId, allowMonteCarloPreview);
    } catch (e) {
      alert("Could not make that swap: " + e.message);
    }
  })();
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
  const kickY = clamp(spotY + kickerOffset.dy, 2, 98);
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
  return {kick: {x: kickX, y: kickY}, end: {x: postX, y: clamp(endY, 2, 98)}};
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
        x: clamp(x0 + dx * xSign, 3, 147), y: clamp(y0 + dy, 2, 98),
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
function pitchHashMarksSvg() {
  // Touchlines are y=0/100 (70m real width) - 5m/15m-from-touchline rows,
  // mirrored on both sides (each `m` measured in from its OWN nearest
  // touchline, not a single running coordinate).
  const rows = [5, 15].flatMap(m => { const y = (m / 70) * 100; return [y, 100 - y]; });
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
// The static field/lines, shared by every pitch diagram below - a 150x100
// viewBox (see the coordinate-system comment above `ZONE_X`).
function pitchFrameSvg() {
  const homeFive = pitchLineX(5 / 22, true), awayFive = pitchLineX(5 / 22, false);
  const homeTen = pitchTenMetreX(true), awayTen = pitchTenMetreX(false);
  return `
    <rect x="0" y="0" width="150" height="100" class="pitch-field"/>
    <rect x="0" y="0" width="${ZONE_X.home_tryline}" height="100" class="pitch-ingoal"/>
    <rect x="${ZONE_X.away_tryline}" y="0" width="${150 - ZONE_X.away_tryline}" height="100" class="pitch-ingoal"/>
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

// Markup for one player dot - colored by the REAL team's own jersey color
// when it's a known real union (`colors.home`/`colors.away`, from
// `data/sources/team_colors.py` via `/api/logos`), falling back to the
// generic high-contrast home/away colors (style.css's `.pitch-dot-home`/
// `-away`) for a custom/mixed-pool/Legends team that has no single real
// jersey to look up - 2-letter position label, text color auto-picked for
// readability against whatever the actual fill color turns out to be.
function playerDotMarkup(p, colors) {
  const color = p.isHome ? colors?.home : colors?.away;
  const fillStyle = color ? ` style="fill:${color}"` : "";
  const fallbackClass = color ? "" : (p.isHome ? " pitch-dot-home" : " pitch-dot-away");
  return `
    <g class="pitch-dot${fallbackClass}" transform="translate(${p.x},${p.y})">
      <circle r="2.2"${fillStyle}/>
      <text y="0.8" style="fill:${readableTextColor(color)}">${POSITION_ABBREV[p.position] || ""}</text>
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
const TEAM_SHEET_FORMATION = {
  "Loosehead Prop": {x: 18, y: 38}, "Hooker": {x: 18, y: 50}, "Tighthead Prop": {x: 18, y: 62},
  "Lock (4)": {x: 28, y: 42}, "Lock (5)": {x: 28, y: 58},
  "Blindside Flanker": {x: 36, y: 30}, "Openside Flanker": {x: 36, y: 70}, "Number 8": {x: 40, y: 50},
  "Scrum-half": {x: 54, y: 50}, "Fly-half": {x: 66, y: 50},
  "Left Wing": {x: 90, y: 12}, "Inside Centre": {x: 76, y: 38}, "Outside Centre": {x: 82, y: 62}, "Right Wing": {x: 90, y: 88},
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

function pitchSvgHtml(id) {
  return `<svg class="pitch-svg" id="${id}" viewBox="0 0 150 100">
    ${pitchFrameSvg()}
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
      onScoreUpdate(s.home, s.away);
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
const REPORT_SETUP_IDS = {report: "friendly-setup", "draft-report": "draft-setup"};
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
  const performerRows = (data.top_performers || []).slice(0, 8).map(p => `
    <tr><td>${p.name}</td><td>${p.team}</td><td>${p.performance_score}</td>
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
    ${performerRows ? `<h3>Top performers (match performance score)</h3><table class="stats">
      <tr><th>Player</th><th>Team</th><th>Score</th><th>Tries</th><th>Carries</th><th>Metres</th><th>Tackles made/missed</th><th>Turnovers won</th></tr>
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
      <tr><th>Player</th><th>Team</th><th>Score</th><th>Tries</th><th>Carries</th><th>Metres</th><th>Tackles made/missed</th><th>Turnovers won</th></tr>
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

// ===================== Tournament mode =====================

let tournamentOptions = null;
let squadModeEnabled = false; // "fresh squad every match" toggle, see setupTournamentUI
// name -> TeamBuilder (fixed-lineup mode) | {teamId, name} | {squadPlayerIds, name} (squad mode)
const tournamentBuilders = {};

// A big-image showcase card, same visual treatment the user liked in the
// Trophy Cabinet (14c/14d) - a real trophy photo where we have one
// (`TROPHY_IMAGES`), else the competition's own crest (`COMPETITION_LOGOS`),
// else a blank placeholder (never broken layout).
function showcaseCardHtml(logoKey, title, desc, dataAttrs) {
  // Tournament Mode wants the competition's current LOGO/crest here, not
  // its trophy photo (that's Trophy Cabinet-only, per the user) - only
  // `COMPETITION_LOGOS`, never `TROPHY_IMAGES`.
  const src = logoKey ? COMPETITION_LOGOS[logoKey] : null;
  const imgHtml = src
    ? `<img src="${src}" alt="" style="width:100%;max-width:220px;height:160px;object-fit:contain;">`
    : `<span class="logo-ph" style="display:inline-block;width:220px;height:160px"></span>`;
  return `
    <button class="card" style="align-items:center;text-align:center"${dataAttrs ? " " + dataAttrs : ""}>
      ${imgHtml}
      <span class="card-title">${title}</span>
      ${desc ? `<span class="card-desc">${desc}</span>` : ""}
    </button>`;
}

// Top-level Tournament mode screen: 3 hubs (the user's own requested
// restructuring - "National Tournaments, League Tournaments, Custom
// Tournament" on the first screen, every real competition directly
// clickable from inside its hub instead of today's flat type list).
const TOURNAMENT_HUBS = [
  {id: "national", title: "National Tournaments", desc: "International competitions - Six Nations, Rugby Championship, Rugby World Cup and more."},
  {id: "league", title: "League Tournaments", desc: "Domestic club leagues and European cross-league cups."},
  {id: "custom", title: "Custom Tournament", desc: "Pick any teams yourself - round robin, home & away, or pool + knockout."},
];

// Each national entry either drives the existing single real-fixture flow
// directly (`realKey`), or - for the 3 competitions that have BOTH a modern
// real-fixture replay AND historical real editions - merges the two behind
// one "pick a season/edition" screen (`merge`), so clicking "Rugby World
// Cup" leads straight to a year picker instead of two separate top-level
// cards for "2027 Rugby World Cup" and "Historical Rugby World Cup".
const NATIONAL_TOURNAMENT_ENTRIES = [
  {id: "world_cup", title: "Rugby World Cup", logoKey: "world_cup", merge: {kind: "world_cup"}},
  {id: "six_nations", title: "Six Nations", logoKey: "six_nations", merge: {kind: "six_nations", realKey: "six_nations", historicalType: "historical_sn"}},
  {id: "rugby_championship", title: "Rugby Championship", logoKey: "rugby_championship", merge: {kind: "rugby_championship", realKey: "rugby_championship", historicalType: "historical_rc"}},
  {id: "nations_championship", title: "Nations Championship", logoKey: "nations_championship", realKey: "nations_championship"},
  {id: "autumn_nations_series", title: "Autumn Nations Series", logoKey: "autumn_nations_series", realKey: "autumn_nations_series"},
  {id: "pacific_nations_cup", title: "Pacific Nations Cup", logoKey: "pacific_nations_cup", realKey: "pacific_nations_cup"},
  {id: "rugby_europe_championship", title: "Rugby Europe Championship", logoKey: "rugby_europe_championship", realKey: "rugby_europe_championship"},
  {id: "international_test_matches", title: "International Test Matches", logoKey: "international_test_matches", realKey: "international_test_matches"},
];

const LEAGUE_TOURNAMENT_ENTRIES = [
  {id: "premiership", title: "Premiership Rugby", logoKey: "premiership", clubLeague: "premiership"},
  {id: "top14", title: "Top 14", logoKey: "top14", clubLeague: "top14"},
  {id: "urc", title: "United Rugby Championship", logoKey: "urc", clubLeague: "urc"},
  {id: "super_rugby", title: "Super Rugby Pacific", logoKey: "super_rugby", clubLeague: "super_rugby"},
  {id: "champions_cup", title: "European Champions Cup", logoKey: "champions_cup", clubLeague: "champions_cup"},
  {id: "challenge_cup", title: "EPCR Challenge Cup", logoKey: "challenge_cup", clubLeague: "challenge_cup"},
];

async function setupTournamentUI() {
  tournamentOptions = await api("/api/tournament/options");
  renderTournamentTypePicker();
}

function renderTournamentTypePicker() {
  const container = document.getElementById("tournament-section");
  container.innerHTML = `
    <h2>Tournament mode</h2>
    <div class="row">
      <label class="muted"><input type="checkbox" id="squad-mode-toggle" ${squadModeEnabled ? "checked" : ""}> Fresh squad every match
        (auto-draft a new best XV before each match from each team's full pool - an injury/red
        card sidelines that player for the team's next match, instead of one fixed lineup for the
        whole tournament)</label>
    </div>
    <div class="card-grid" id="tournament-hub-cards"></div>
    <div id="tournament-config"></div>
    <div id="tournament-teams"></div>
    <div id="tournament-run-area"></div>
    <div id="tournament-report"></div>`;
  document.getElementById("squad-mode-toggle").onchange = (e) => { squadModeEnabled = e.target.checked; };
  const cardsBox = document.getElementById("tournament-hub-cards");
  cardsBox.innerHTML = TOURNAMENT_HUBS.map(h => showcaseCardHtml(null, h.title, h.desc, `data-hub="${h.id}"`)).join("");
  applyNiceGridColumns(cardsBox, TOURNAMENT_HUBS.length);
  cardsBox.querySelectorAll("[data-hub]").forEach(btn => {
    btn.onclick = () => {
      const hub = TOURNAMENT_HUBS.find(h => h.id === btn.dataset.hub);
      if (hub.id === "custom") {
        // Nothing to choose between for Custom Tournament - skip straight
        // to its own setup instead of a 1-card intermediate screen.
        navTo("tournament-type-custom", "Custom tournament", () => {
          showScreen("screen-tournament");
          renderTournamentTypeScreen("custom");
        });
        return;
      }
      navTo("tournament-hub-" + hub.id, hub.title, () => {
        showScreen("screen-tournament");
        renderTournamentHubScreen(hub.id);
      });
    };
  });
}

function renderTournamentHubScreen(hubId) {
  const container = document.getElementById("tournament-section");
  const entries = hubId === "national" ? NATIONAL_TOURNAMENT_ENTRIES : LEAGUE_TOURNAMENT_ENTRIES;
  container.innerHTML = `
    <div class="row">
      <button id="tournament-back-to-hubs">&laquo; Choose a different tournament type</button>
    </div>
    <div class="card-grid" id="tournament-entry-cards"></div>
    <div id="tournament-config"></div>
    <div id="tournament-teams"></div>
    <div id="tournament-run-area"></div>
    <div id="tournament-report"></div>`;
  document.getElementById("tournament-back-to-hubs").onclick = () => {
    navStack.pop();
    navStack[navStack.length - 1].onShow();
    renderBreadcrumb();
  };
  const cardsBox = document.getElementById("tournament-entry-cards");
  cardsBox.innerHTML = entries.map(e => showcaseCardHtml(e.logoKey, e.title, null, `data-entry="${e.id}"`)).join("");
  applyNiceGridColumns(cardsBox, entries.length);
  cardsBox.querySelectorAll("[data-entry]").forEach(btn => {
    btn.onclick = () => {
      const entry = entries.find(e => e.id === btn.dataset.entry);
      navTo("tournament-entry-" + entry.id, entry.title, () => {
        showScreen("screen-tournament");
        renderTournamentEntryScreen(entry);
      });
    };
  });
}

function renderTournamentEntryScreen(entry) {
  const container = document.getElementById("tournament-section");
  container.innerHTML = `
    <div class="row">
      <button id="tournament-back-to-entries">&laquo; Choose a different competition</button>
      <button id="tournament-restart-btn" type="button">Restart tournament</button>
    </div>
    <div id="tournament-config"></div>
    <div id="tournament-teams"></div>
    <div id="tournament-run-area"></div>
    <div id="tournament-report"></div>`;
  document.getElementById("tournament-back-to-entries").onclick = () => {
    navStack.pop();
    navStack[navStack.length - 1].onShow();
    renderBreadcrumb();
  };
  document.getElementById("tournament-restart-btn").onclick = () => renderTournamentEntryScreen(entry);

  if (entry.clubLeague) {
    renderTournamentConfig("real_club");
    const leagueSel = document.getElementById("t-club-league");
    if (leagueSel) leagueSel.value = entry.clubLeague;
    return;
  }
  if (entry.merge) {
    renderMergedCompetitionPicker(entry);
    return;
  }
  renderSimpleRealCompetitionPicker(entry);
}

// A competition with only a modern real-fixture replay (no historical
// editions tracked) - reuses the existing generic "real" config screen,
// just scoped down to this one entry's card (the hub/entry click already
// made the competition choice, no need to show every other one again).
function renderSimpleRealCompetitionPicker(entry) {
  renderTournamentConfig("real");
  scopeRealCardsToKey(entry.realKey);
}

// After `renderTournamentConfig("real")` builds its own full "every real
// competition" card list (`t-real-cards`), strips it down to just the ONE
// competition the hub/entry click (or merged-picker edition choice)
// already decided on - otherwise every other competition's card stays
// visible and clickable underneath the just-loaded team list, which reads
// as "I already picked a tournament, why is it asking again?" (the bug
// the user flagged).
function scopeRealCardsToKey(key) {
  const cardsBox = document.getElementById("t-real-cards");
  if (!cardsBox) return;
  const btn = cardsBox.querySelector(`[data-key="${key}"]`);
  cardsBox.innerHTML = "";
  if (btn) cardsBox.appendChild(btn);
}

// Merges today's separate modern (`real`/`wc2027`) and historical
// (`historical`/`historical_sn`/`historical_rc`) code paths into one
// per-competition "pick a season/edition" screen, per the user's own
// request - picking an edition just drives the existing underlying flow
// (pre-filled/pre-clicked), no change to how squads are actually loaded.
function renderMergedCompetitionPicker(entry) {
  const cfg = document.getElementById("tournament-config");
  if (entry.merge.kind === "world_cup") {
    cfg.innerHTML = `
      <div class="row">
        <label class="muted">Edition:
          <select id="t-wc-edition"><option value="2027">2027 (upcoming, real pool draw)</option></select>
        </label>
        <button id="t-wc-pick-load">Continue</button>
        <span class="muted" id="t-wc-pick-status"></span>
      </div>`;
    api("/api/historical_rwc/years").then(res => {
      const sel = document.getElementById("t-wc-edition");
      if (!sel) return;
      sel.insertAdjacentHTML("beforeend", res.years.map(y => `<option value="${y}">${y}</option>`).join(""));
    });
    document.getElementById("t-wc-pick-load").onclick = () => {
      const edition = document.getElementById("t-wc-edition").value;
      if (edition === "2027") {
        renderTournamentConfig("wc2027");
        return;
      }
      renderTournamentConfig("historical");
      const yearSel = document.getElementById("t-hist-year");
      const loadBtn = document.getElementById("t-hist-load");
      const trySet = () => {
        if (!yearSel || !loadBtn) return;
        if (yearSel.options.length) {
          yearSel.value = edition;
          loadBtn.click();
        } else {
          setTimeout(trySet, 50);
        }
      };
      trySet();
    };
    return;
  }
  // Six Nations / Rugby Championship.
  cfg.innerHTML = `
    <div class="row">
      <label class="muted">Season/edition:
        <select id="t-merge-year"></select>
      </label>
      <button id="t-merge-load">Continue</button>
      <span class="muted" id="t-merge-status"></span>
    </div>`;
  const sel = document.getElementById("t-merge-year");
  sel.innerHTML = SEASON_YEARS.map(y => `<option value="modern:${y}">${y} (real fixture replay)</option>`).join("");
  const historicalEndpoint = entry.merge.historicalType === "historical_sn" ? "historical_six_nations" : "historical_rugby_championship";
  api(`/api/${historicalEndpoint}/years`).then(res => {
    sel.insertAdjacentHTML("beforeend", res.years.map(y => `<option value="hist:${y}">${y} (historical)</option>`).join(""));
  });
  document.getElementById("t-merge-load").onclick = () => {
    const [kind, year] = document.getElementById("t-merge-year").value.split(":");
    if (kind === "modern") {
      renderTournamentConfig("real");
      const seasonSel = document.getElementById("t-real-season");
      if (seasonSel) seasonSel.value = year;
      scopeRealCardsToKey(entry.merge.realKey);
      const btn = document.querySelector(`#t-real-cards [data-key="${entry.merge.realKey}"]`);
      if (btn) btn.click();
      return;
    }
    renderTournamentConfig(entry.merge.historicalType);
    const prefix = entry.merge.historicalType === "historical_sn" ? "t-hsn" : "t-hrc";
    const yearSel = document.getElementById(`${prefix}-year`);
    const loadBtn = document.getElementById(`${prefix}-load`);
    const trySet = () => {
      if (!yearSel || !loadBtn) return;
      if (yearSel.options.length) {
        yearSel.value = year;
        loadBtn.click();
      } else {
        setTimeout(trySet, 50);
      }
    };
    trySet();
  };
}

function renderTournamentTypeScreen(ttype) {
  const container = document.getElementById("tournament-section");
  container.innerHTML = `
    <div class="row">
      <button id="tournament-back-to-types">&laquo; Choose a different tournament type</button>
      <button id="tournament-restart-btn" type="button">Restart tournament</button>
    </div>
    <div id="tournament-config"></div>
    <div id="tournament-teams"></div>
    <div id="tournament-run-area"></div>
    <div id="tournament-report"></div>`;
  document.getElementById("tournament-back-to-types").onclick = () => {
    navStack.pop();
    navStack[navStack.length - 1].onShow();
    renderBreadcrumb();
  };
  // Restart, reachable from WITHIN an in-progress or finished tournament
  // screen, not just by navigating all the way back out first (user's own
  // request). Reuses `renderTournamentConfig`'s own fresh-start reset
  // exactly - the same clearing/un-hiding logic the "choose a type" flow
  // already relies on, applied to the SAME type instead of a different one.
  document.getElementById("tournament-restart-btn").onclick = () => renderTournamentConfig(ttype);
  renderTournamentConfig(ttype);
}

// Once "Play my matches" starts a live, user-controlled fixture, the
// squad-setup screens above it (season/edition pickers, the auto-drafted
// team list) are done being useful and just add visual clutter around the
// pitch/commentary the user actually needs to focus on - hide them while a
// live match is in progress. Restored (via the normal innerHTML rebuild)
// whenever the user picks a tournament type again from scratch.
function setSetupSectionsVisible(visible) {
  for (const id of ["tournament-config", "tournament-teams"]) {
    const el = document.getElementById(id);
    if (el) el.style.display = visible ? "" : "none";
  }
}

function renderTournamentConfig(ttype) {
  const cfg = document.getElementById("tournament-config");
  document.getElementById("tournament-teams").innerHTML = "";
  document.getElementById("tournament-run-area").innerHTML = "";
  document.getElementById("tournament-run-area").classList.remove("hidden");
  document.getElementById("tournament-report").innerHTML = "";
  setSetupSectionsVisible(true);

  if (ttype === "real") {
    cfg.innerHTML = `
      <p class="muted">Pick a competition and season, then pick which team(s)
      you want to draft yourself - every other team auto-drafts its own real
      pool's best XV, so you don't have to build all of them.</p>
      <div class="row">
        <label class="muted">Season: ${seasonSelectHtml("t-real-season", tournamentOptions.default_season)}</label>
      </div>
      <div class="card-grid" id="t-real-cards"></div>
      <span class="muted" id="t-real-status"></span>`;
    const cardsBox = document.getElementById("t-real-cards");
    cardsBox.innerHTML = tournamentOptions.real_keys.map(key => `
      <button class="card" data-key="${key}"${competitionLogoCardStyle(key)}>
        <span class="card-title">${(tournamentOptions.real_key_names || {})[key] || key}</span>
      </button>`).join("");
    applyNiceGridColumns(cardsBox, tournamentOptions.real_keys.length);
    cardsBox.querySelectorAll("[data-key]").forEach(btn => {
      btn.onclick = async () => {
        const key = btn.dataset.key;
        const season = document.getElementById("t-real-season").value || tournamentOptions.default_season;
        const status = document.getElementById("t-real-status");
        setStatus(status, "loading fixture list...");
        try {
          const res = await api(`/api/tournament/real/teams?key=${encodeURIComponent(key)}&season=${encodeURIComponent(season)}`);
          setStatus(status, `${res.teams.length} teams in this competition.`);
          const entries = res.teams.map(name => ({name, code: res.code_by_nation[name], season}));
          buildTournamentTeamPanels(entries);
          renderTournamentRunArea({type: "real", key, season});
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      };
    });
  } else if (ttype === "real_club") {
    cfg.innerHTML = `
      <p class="muted">Pick a domestic league and season, then pick which club(s)
      you want to draft yourself - every other club auto-drafts its own real
      pool's best XV. Replays that league's actual real-world fixture list
      (home &amp; away legs, real dates).</p>
      <div class="row">
        <label class="muted">League:
          <select id="t-club-league">
            ${tournamentOptions.club_league_keys.map(key => `<option value="${key}">${(tournamentOptions.club_league_names || {})[key] || key}</option>`).join("")}
          </select>
        </label>
        <label class="muted">Season: ${seasonSelectHtml("t-club-season", tournamentOptions.club_default_season)}</label>
        <button id="t-club-load">Load this league's real fixtures</button>
        <span class="muted" id="t-club-status"></span>
      </div>`;
    document.getElementById("t-club-load").onclick = async () => {
      const league = document.getElementById("t-club-league").value;
      const season = document.getElementById("t-club-season").value || tournamentOptions.club_default_season;
      const status = document.getElementById("t-club-status");
      setStatus(status, "loading fixture list...");
      try {
        const res = await api(`/api/tournament/real_club/teams?league=${encodeURIComponent(league)}&season=${encodeURIComponent(season)}`);
        setStatus(status, `${res.teams.length} clubs in this league.`);
        const entries = res.teams.map(name => ({name, code: res.code_by_name[name], season, isClub: true}));
        buildTournamentTeamPanels(entries);
        renderTournamentRunArea({type: "real_club", league, season});
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  } else if (ttype === "wc2027") {
    cfg.innerHTML = `
      <div class="row">
        <label class="muted">Fixture order:
          <select id="t-wc-mode"><option value="specific">Specific (drawn order)</option><option value="random">Random</option></select>
        </label>
      </div>`;
    const wc = tournamentOptions.world_cup_2027;
    const entries = wc.teams.map(name => ({name, code: wc.code_by_nation[name]}));
    buildTournamentTeamPanels(entries, {pools: wc.pools});
    // Moved below the team panels (used to sit above them, pushing the
    // more important "which team is yours?"/fixture-order controls
    // further down the screen - the user's own reported feedback).
    document.getElementById("tournament-teams").insertAdjacentHTML("beforeend",
      `<p class="muted">24 teams, 6 real pools (see README). Pick which team(s)
      you want to draft yourself - the rest auto-draft their own real 2026 pool's best XV.</p>`);
    renderTournamentRunArea({type: "world_cup_2027"});
  } else if (ttype === "historical") {
    cfg.innerHTML = `
      <div class="row">
        <select id="t-hist-year"></select>
        <button id="t-hist-load">Load this World Cup's real squads</button>
        <span class="muted" id="t-hist-status"></span>
      </div>
      <p class="muted">Real pool draw + every participant's real roster from that edition's
      Wikipedia squads page (pre-2018 ratings are a position-archetype estimate scaled by that
      union's competitiveness, not scouted - see README). Pick which team(s) you want to draft
      yourself; the rest auto-draft their own real squad's best XV.</p>`;
    api("/api/historical_rwc/years").then(res => {
      const sel = document.getElementById("t-hist-year");
      if (!sel) return;
      sel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
    });
    document.getElementById("t-hist-load").onclick = async () => {
      const year = document.getElementById("t-hist-year").value;
      const status = document.getElementById("t-hist-status");
      setStatus(status, "loading real squads from Wikipedia (first time is network-heavy, ~20 teams - cached after)...");
      try {
        const res = await api(`/api/historical_rwc/${year}`);
        const teamNames = Object.keys(res.squads);
        setStatus(status, `${teamNames.length} teams - pools: ` +
          Object.entries(res.pools).map(([p, ts]) => `${p}: ${ts.join(", ")}`).join(" | "));
        const entries = teamNames.map(name => ({name, fixedPool: res.squads[name]}));
        buildTournamentTeamPanels(entries, {pools: res.pools});
        renderTournamentRunArea({type: "historical_world_cup", year: parseInt(year, 10)});
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  } else if (ttype === "historical_sn") {
    cfg.innerHTML = `
      <div class="row">
        <select id="t-hsn-year"></select>
        <button id="t-hsn-load">Load this edition's real squads</button>
        <span class="muted" id="t-hsn-status"></span>
      </div>
      <p class="muted">Real squads (pre-rugbydata era, archetype-based ratings where no real stats
      cross-reference - see README). 2000-2008 replays the REAL chronological fixture order
      (parsed off that year's own season article); 2009-2021 still uses a synthetic round-robin
      order (no fixture list survives on the squads page those years read from). Pick which
      team(s) you want to draft yourself; the rest auto-draft their best XV.</p>`;
    api("/api/historical_six_nations/years").then(res => {
      const sel = document.getElementById("t-hsn-year");
      if (!sel) return;
      sel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
    });
    document.getElementById("t-hsn-load").onclick = async () => {
      const year = document.getElementById("t-hsn-year").value;
      const status = document.getElementById("t-hsn-status");
      setStatus(status, "loading real squads from Wikipedia (first time is network-heavy - cached after)...");
      try {
        const res = await api(`/api/historical_six_nations/${year}`);
        const teamNames = Object.keys(res.squads);
        setStatus(status, `${teamNames.length} teams loaded.`);
        const entries = teamNames.map(name => ({name, fixedPool: res.squads[name]}));
        buildTournamentTeamPanels(entries);
        renderTournamentRunArea({type: "historical_six_nations", year: parseInt(year, 10)});
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  } else if (ttype === "historical_rc") {
    cfg.innerHTML = `
      <div class="row">
        <select id="t-hrc-year"></select>
        <button id="t-hrc-load">Load this edition's real squads</button>
        <span class="muted" id="t-hrc-status"></span>
      </div>
      <p class="muted">Real squads AND the real chronological fixture order, both parsed straight
      off that year's own season article (Tri Nations before 2012, Rugby Championship from 2012
      on - Argentina joined that year). Pick which team(s) you want to draft yourself; the rest
      auto-draft their best XV.</p>`;
    api("/api/historical_rugby_championship/years").then(res => {
      const sel = document.getElementById("t-hrc-year");
      if (!sel) return;
      sel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
    });
    document.getElementById("t-hrc-load").onclick = async () => {
      const year = document.getElementById("t-hrc-year").value;
      const status = document.getElementById("t-hrc-status");
      setStatus(status, "loading real squads from Wikipedia (first time is network-heavy - cached after)...");
      try {
        const res = await api(`/api/historical_rugby_championship/${year}`);
        const teamNames = Object.keys(res.squads);
        setStatus(status, `${teamNames.length} teams loaded.`);
        const entries = teamNames.map(name => ({name, fixedPool: res.squads[name]}));
        buildTournamentTeamPanels(entries);
        renderTournamentRunArea({type: "historical_rugby_championship", year: parseInt(year, 10)});
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  } else if (ttype === "custom") {
    cfg.innerHTML = `
      <div class="row">
        <label class="muted">Total teams: <input type="number" id="t-custom-total" value="4" style="width:60px"></label>
        <label class="muted">How many will you draft yourself: <input type="number" id="t-custom-mine" value="1" style="width:60px"></label>
        <button id="t-custom-setup">Set up teams</button>
      </div>
      <p class="muted">The rest default to a suggested strong union's auto-drafted best XV, but
      each one is editable - pick a different union, a specific season, or the Legends (Hall of
      Fame) roster instead - so you only have to build the ones you care about by hand.</p>
      <div id="t-custom-names-area"></div>
      <div class="row">
        <label class="muted">Order:
          <select id="t-custom-order"><option value="specific">As set up</option><option value="random">Random</option></select>
        </label>
        <label class="muted">Format:
          <select id="t-custom-format">
            <option value="round_robin">Round robin</option>
            <option value="round_robin_home_away">Round robin (home+away)</option>
            <option value="pool_knockout">Pools + knockout</option>
          </select>
        </label>
        <label class="muted">Pools: <input type="number" id="t-custom-pools" value="2" style="width:50px"></label>
      </div>`;
    document.getElementById("t-custom-setup").onclick = () => {
      const total = parseInt(document.getElementById("t-custom-total").value || "4", 10);
      const mine = Math.min(parseInt(document.getElementById("t-custom-mine").value || "1", 10), total);
      const namesArea = document.getElementById("t-custom-names-area");
      namesArea.innerHTML = Array.from({length: mine}, (_, i) =>
        `<input type="text" class="t-custom-myname" placeholder="Your team ${i + 1} name" style="margin:3px">`
      ).join("") + ` <button id="t-custom-confirm">Confirm teams</button>`;
      document.getElementById("t-custom-confirm").onclick = () => {
        const myNames = Array.from(document.querySelectorAll(".t-custom-myname")).map(i => i.value.trim()).filter(Boolean);
        if (myNames.length !== mine) { alert(`Enter all ${mine} of your team names.`); return; }

        const fillOrder = tournamentOptions.strong_unions_fill_order;
        const autoCount = total - mine;
        const autoEntries = [];
        for (let i = 0; i < autoCount; i++) {
          const code = fillOrder[i % fillOrder.length];
          const union = UNIONS.find(u => u.code === code);
          // "auto_pick": auto-drafted for you, but you can change which
          // union/season (or use the Legends roster instead) before it runs -
          // not locked to the suggested fill-order team.
          autoEntries.push({name: union ? union.name : code, code, forceMode: "auto_pick"});
        }
        const manualEntries = myNames.map(n => ({name: n, forceMode: "manual"}));
        buildTournamentTeamPanels([...manualEntries, ...autoEntries], {allowDreamTeam: true});
        renderTournamentRunArea({type: "custom"});
      };
    };
  }
}

/**
 * entries: [{name, code?, season?, forceMode?: "manual"|"auto"}]
 * Each team defaults to a choice between auto-drafting its own real pool's
 * best XV (one click, instant) or drafting it yourself (expands a normal
 * TeamBuilder panel) - `forceMode` skips straight to one or the other
 * (used by the custom-tournament flow, where that choice was already made
 * by picking "how many will you draft yourself").
 */
/**
 * Squad-mode team panel: pick a union+season (or Legends), fetch that
 * pool's player ids, and register it as this team's squad - no lineup
 * drafting here, `Tournament(squads=...)` auto-drafts a fresh best XV
 * from this exact pool before every match it plays.
 */
function renderSquadPicker(row, entry) {
  const name = entry.name;
  // Placeholder so "still need" correctly lists this team until a pool is
  // actually loaded - without this, a team that never got a pool loaded
  // simply has no key in tournamentBuilders at all, and the hint (which
  // only checks teams it already knows about) wrongly says "All teams
  // ready" even though nothing was registered for it.
  tournamentBuilders[name] = {squadPlayerIds: null, name};

  // "Which team is yours?" pre-step picked someone else (or no one) for
  // this team: auto-load its default union's pool with no click needed,
  // same as the non-squad-mode path's `runAutoDraft`. Returns a Promise
  // so the caller can wait for every auto-loaded team before running the
  // tournament straight through.
  if (entry.forceMode === "auto" && entry.code) {
    row.innerHTML = `${logoImgHtml(entry.code, 64)}<strong>${name}</strong> <span class="muted">auto-loading pool...</span>`;
    return api(`/api/pool/${entry.code}?season=${encodeURIComponent(entry.season || "2026")}`)
      .then(players => {
        tournamentBuilders[name] = {squadPlayerIds: players.map(p => p.id), name};
        row.innerHTML = `${logoImgHtml(entry.code, 64)}<strong>${name}</strong> <span class="muted">${players.length} players in the pool - ready.</span>`;
        updateTournamentRunHint();
      })
      .catch(e => {
        row.innerHTML = `<strong>${name}</strong> <span class="muted">Error: ${e.message}</span>`;
      });
  }

  row.innerHTML = `
    <div class="row">
      <span class="sp-logo">${logoImgHtml(entry.code || name, 24)}</span>
      <strong>${name}</strong>
      <label class="muted"><input type="checkbox" class="sp-legends"> Legends (Hall of Fame) instead</label>
    </div>
    <div class="row sp-union-row">
      <select class="sp-union">${UNIONS.map(u => `<option value="${u.code}" ${u.code === entry.code ? "selected" : ""}>${u.code} - ${u.name}</option>`).join("")}</select>
      ${seasonSelectHtml("", entry.season || "2026").replace('<select id="">', '<select class="sp-season">')}
    </div>
    <div class="row">
      <button class="sp-go">Load pool</button>
      <span class="muted sp-status"></span>
    </div>`;
  const legendsCb = row.querySelector(".sp-legends");
  const unionRow = row.querySelector(".sp-union-row");
  const spLogo = row.querySelector(".sp-logo");
  const spUnion = row.querySelector(".sp-union");
  const status = row.querySelector(".sp-status");
  spUnion.onchange = () => { spLogo.innerHTML = logoImgHtml(spUnion.value, 24); };
  legendsCb.onchange = () => { unionRow.style.display = legendsCb.checked ? "none" : ""; };
  updateTournamentRunHint();
  row.querySelector(".sp-go").onclick = async () => {
    setStatus(status, "loading...");
    try {
      const players = legendsCb.checked
        ? await api("/api/legends")
        : await api(`/api/pool/${spUnion.value}?season=${encodeURIComponent(row.querySelector(".sp-season").value)}`);
      tournamentBuilders[name] = {squadPlayerIds: players.map(p => p.id), name};
      setStatus(status, `${players.length} players in the pool - ready.`);
      updateTournamentRunHint();
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

// "Which team is yours?" pre-step (real competitions / World Cup 2027 /
// historical replays only - Custom Tournament already has its own
// equivalent "how many will you draft yourself" setup step, detected
// below via `entries` already carrying a `forceMode`, so this is skipped
// there rather than showing two overlapping pickers). Picking a team
// here means every OTHER team auto-drafts its own real pool's best XV
// with no further clicks - only the chosen team still gets the normal
// auto-draft/draft-yourself choice. Picking nothing ("none") auto-drafts
// EVERY team and runs the tournament straight through once they're all
// ready - matching "sadece gör" use, not a 6-24-team clicking chore.
window.__tournamentPreselectedMyTeam = undefined;
// Tri-state, read by `renderTournamentRunArea` so it never shows the old
// full "Which team is mine?"/"Play my matches" controls AT THE SAME TIME
// as this pre-step is still waiting to be answered (the bug the user
// actually reported - the old bottom controls were still rendered during
// that single synchronous render right after `buildTournamentTeamPanels`,
// before "Continue" had even been clicked once):
// "none" - no pre-step for this entry set (Custom Tournament's own
//          separate setup flow) - old full UI applies, unchanged.
// "pending" - pre-step is showing, not answered yet - no run controls at
//             all yet, just a placeholder.
// "answered" - pre-step resolved - the simplified one-button UI.
window.__tournamentPreStepMode = "none";

function buildTournamentTeamPanels(entries, opts) {
  opts = opts || {};
  const area = document.getElementById("tournament-teams");
  for (const key of Object.keys(tournamentBuilders)) delete tournamentBuilders[key];
  window.__tournamentPreselectedMyTeam = undefined;

  const hasPresetModes = entries.some(e => e.forceMode);
  if (hasPresetModes || entries.length === 0) {
    window.__tournamentPreStepMode = "none";
    area.innerHTML = `<div id="tournament-panels"></div>`;
    renderTeamPanelsForEntries(entries, null, /*fullyAuto*/ false, opts);
    return;
  }
  window.__tournamentPreStepMode = "pending";

  area.innerHTML = `
    <div class="row" id="tournament-myteam-row">
      <label class="muted">Which team is yours? (optional)
        <select id="t-pre-myteam">
          <option value="">(none - auto-simulate the whole tournament)</option>
          ${entries.map(e => `<option value="${e.name}">${e.name}</option>`).join("")}
        </select>
      </label>
      <button id="t-pre-random" type="button">Random</button>
      <button id="t-pre-continue" type="button">Continue</button>
    </div>
    <div id="tournament-panels"></div>`;
  const sel = document.getElementById("t-pre-myteam");
  document.getElementById("t-pre-random").onclick = () => {
    const pick = entries[Math.floor(Math.random() * entries.length)];
    sel.value = pick.name;
  };
  document.getElementById("t-pre-continue").onclick = () => {
    const myTeam = sel.value || null;
    const preRow = document.getElementById("tournament-myteam-row");
    if (preRow) preRow.remove();
    window.__tournamentPreselectedMyTeam = myTeam;
    window.__tournamentPreStepMode = "answered";
    // The run-area (seed/Run button) was first rendered before this
    // choice was known, as the old-style full UI - rebuild it now as the
    // simplified one-button version (see `renderTournamentRunArea`'s own
    // `preStepRan` check).
    if (window.__tournamentRunParams) renderTournamentRunArea(window.__tournamentRunParams);
    renderTeamPanelsForEntries(entries, myTeam, !myTeam, opts);
  };
}

// FM style, grid consistency: with N selectable panels, a plain
// browser-computed `auto-fill` wrap can strand a lone item on its own row
// (e.g. 5 teams at a width that fits 4 columns -> "4 then 1 alone").
// Picks a column count that either divides N evenly, or - when it
// doesn't - leaves the fullest possible last row (maximizing N mod cols
// among 3/4/5, a real-rugby-sane range: a World Cup pool is 4, Six
// Nations is a flat 6 -> 3x2, etc.). Applied as a CSS custom property so
// it only takes effect at a desktop-ish breakpoint (see style.css) -
// never forces a fixed column count that would overflow a phone screen.
function niceColumnCount(n) {
  if (n <= 1) return 1;
  if (n <= 5) return n;
  for (const c of [4, 3, 5]) {
    if (n % c === 0) return c;
  }
  let best = 4, bestRem = -1;
  for (const c of [3, 4, 5]) {
    const rem = n % c;
    if (rem > bestRem) { bestRem = rem; best = c; }
  }
  return best;
}
function applyNiceGridColumns(el, n) {
  if (el) el.style.setProperty("--grid-cols", String(niceColumnCount(n)));
}

async function renderTeamPanelsForEntries(entries, myTeam, fullyAuto, opts) {
  opts = opts || {};
  const panelsDiv = document.getElementById("tournament-panels");
  const autoPromises = [];

  // Real pool/group structure (e.g. the 2027 World Cup's 6 pools of 4, or
  // a historical World Cup's real draw) - group the panels to match
  // instead of one flat grid spanning every team indiscriminately (the
  // user's own reported feedback: "A B C D grubu olacak şekilde... satır
  // satır onlara dikkat ederek").
  const poolEntries = opts.pools ? Object.entries(opts.pools) : null;
  let rowTargetFor = () => panelsDiv;
  if (poolEntries && poolEntries.length > 1) {
    panelsDiv.innerHTML = poolEntries.map(([label, names]) => {
      const gridId = "pool-grid-" + label.replace(/[^A-Za-z0-9]/g, "_");
      return `<div class="pool-group"><h4>Pool ${label}</h4><div class="pool-grid" id="${gridId}"></div></div>`;
    }).join("");
    const teamToPool = {};
    for (const [label, names] of poolEntries) {
      for (const name of names) teamToPool[name] = label;
      const gridEl = document.getElementById("pool-grid-" + label.replace(/[^A-Za-z0-9]/g, "_"));
      applyNiceGridColumns(gridEl, names.length);
    }
    rowTargetFor = (name) => {
      const label = teamToPool[name];
      const gridEl = label && document.getElementById("pool-grid-" + label.replace(/[^A-Za-z0-9]/g, "_"));
      return gridEl || panelsDiv;
    };
  } else {
    panelsDiv.innerHTML = "";
    applyNiceGridColumns(panelsDiv, entries.length);
  }

  for (const entry of entries) {
    if (myTeam !== undefined && myTeam !== null) {
      if (entry.name !== myTeam) entry.forceMode = entry.forceMode || "auto";
    } else if (fullyAuto) {
      entry.forceMode = entry.forceMode || "auto";
    }
    const name = entry.name;
    const rowId = "tt_" + name.replace(/[^A-Za-z0-9]/g, "_") + "_" + Math.random().toString(36).slice(2, 7);
    const row = document.createElement("div");
    row.className = "panel";
    row.id = `panel-${rowId}`;
    rowTargetFor(name).appendChild(row);

    if (squadModeEnabled) {
      if (entry.fixedPool) {
        // Already a known pool (a historical squad, or the 2027 draw's
        // suggested union) - nothing to pick, just use it as the squad.
        tournamentBuilders[name] = {squadPlayerIds: entry.fixedPool.map(p => p.id), name};
        row.innerHTML = `${logoImgHtml(name, 64)}<strong>${name}</strong> ` +
          `<span class="muted">squad ready (${entry.fixedPool.length} players - fresh XV drafted each match)</span>`;
        updateTournamentRunHint();
      } else {
        const p = renderSquadPicker(row, entry);
        if (p) autoPromises.push(p);
      }
      continue;
    }

    const runAutoDraft = async () => {
      row.innerHTML = `<strong>${name}</strong> <span class="muted">auto-drafting...</span>`;
      try {
        const res = entry.fixedPool
          ? await api("/api/team/auto_from_ids", {
              method: "POST", headers: {"Content-Type": "application/json"},
              body: JSON.stringify({name, player_ids: entry.fixedPool.map(p => p.id)}),
            })
          : await api("/api/team/auto", {
              method: "POST", headers: {"Content-Type": "application/json"},
              body: JSON.stringify({name, code: entry.code, season: entry.season}),
            });
        tournamentBuilders[name] = {teamId: res.team_id, name};
        row.innerHTML = `${logoImgHtml(res.code || name, 64)}<strong>${name}</strong> <span class="muted">auto-drafted${res.code ? " (" + res.code + ")" : ""}${res.problems.length ? " - " + res.problems.join("; ") : " - ready"}</span>`;
        updateTournamentRunHint();
      } catch (e) {
        row.innerHTML = `<strong>${name}</strong> <span class="muted">Error: ${e.message}</span>`;
      }
    };
    const startManualDraft = async () => {
      // This is a REAL competition's own team (`entry.code` known) - the
      // user's own reported bug: "manuel draft" used to open a free,
      // cross-team/cross-club pool picker (as if this were Friendly/Draft
      // mode), letting a player end up drafted into the wrong squad
      // entirely (a club player inside a national Rugby World Cup squad,
      // for instance). A real competing team's roster is already known -
      // fetch ITS OWN real pool (same endpoint `/api/team/auto` already
      // uses for this exact team) and hand-pick 23 from THAT, exactly like
      // the historical-squad entries already do via `fixedPool`.
      if (!entry.fixedPool && entry.code) {
        row.innerHTML = `<strong>${name}</strong> <span class="muted">loading ${name}'s real squad...</span>`;
        try {
          const url = entry.isClub
            ? `/api/club_pool/${entry.code}?season=${encodeURIComponent(entry.season || "")}`
            : `/api/pool/${entry.code}?season=${encodeURIComponent(entry.season || "2026")}`;
          entry.fixedPool = await api(url);
        } catch (e) {
          row.innerHTML = `<strong>${name}</strong> <span class="muted">Error loading squad: ${e.message}</span> <button class="redo-pick">Try again</button>`;
          row.querySelector(".redo-pick").onclick = startManualDraft;
          return;
        }
      }
      row.innerHTML = "";
      // A manual TeamBuilder (pitch grid, candidate list, etc.) needs far
      // more room than the compact "ready" status panels the grid layout
      // (#tournament-panels) is sized for - span the full grid width
      // instead of being squeezed into one narrow column.
      row.style.gridColumn = "1 / -1";
      const builderDiv = document.createElement("div");
      builderDiv.id = `panel-${rowId}_builder`;
      row.appendChild(builderDiv);
      const builder = new TeamBuilder(`${rowId}_builder`, {
        title: name, fixedName: name, fixedPool: entry.fixedPool || null,
        allowDreamTeam: !!opts.allowDreamTeam,
      });
      tournamentBuilders[name] = builder;
    };

    const runAutoDraftFromPicker = async (code, season, useLegends, dreamTeamYear) => {
      row.innerHTML = `<strong>${name}</strong> <span class="muted">auto-drafting...</span>`;
      try {
        let res;
        if (dreamTeamYear) {
          const players = await api(`/api/dream_team/${dreamTeamYear}`);
          res = await api("/api/team/auto_from_ids", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name, player_ids: players.map(p => p.id)}),
          });
        } else if (useLegends) {
          const legends = await api("/api/legends");
          res = await api("/api/team/auto_from_ids", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name, player_ids: legends.map(p => p.id)}),
          });
        } else {
          res = await api("/api/team/auto", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name, code, season}),
          });
        }
        tournamentBuilders[name] = {teamId: res.team_id, name};
        const label = dreamTeamYear ? ` (World Rugby Dream Team ${dreamTeamYear})` : useLegends ? " (Legends)" : res.code ? " (" + res.code + ")" : "";
        row.style.gridColumn = ""; // back to a compact grid cell now that only a short "ready" line is shown
        row.innerHTML = `${logoImgHtml(dreamTeamYear ? "World Rugby" : (res.code || name), 64)}<strong>${name}</strong> <span class="muted">auto-drafted${label}${res.problems.length ? " - " + res.problems.join("; ") : " - ready"}</span>
          <button class="redo-pick">Change team/year...</button>`;
        row.querySelector(".redo-pick").onclick = renderAutoPicker;
        updateTournamentRunHint();
      } catch (e) {
        row.innerHTML = `<strong>${name}</strong> <span class="muted">Error: ${e.message}</span> <button class="redo-pick">Try again</button>`;
        row.querySelector(".redo-pick").onclick = renderAutoPicker;
      }
    };

    function renderAutoPicker() {
      tournamentBuilders[name] = {teamId: null, name}; // placeholder so "still need" hints count it until confirmed
      row.style.gridColumn = "1 / -1"; // several rows of controls - needs the full grid width, not one narrow column
      row.innerHTML = `
        <div class="row">
          <strong>${name}</strong> <span class="muted">(auto-fills with a suggested union - change it here if you want a different one, a specific season, a club, or the Legends roster)</span>
        </div>
        <div class="row">
          <label class="muted"><input type="checkbox" class="ap-club"> Club instead</label>
          <label class="muted"><input type="checkbox" class="ap-legends"> Legends (Hall of Fame) instead</label>
          ${opts.allowDreamTeam ? `<label class="muted"><input type="checkbox" class="ap-dream-team"> World Rugby Dream Team instead</label>
          <select class="ap-dt-year" style="display:none"></select>` : ""}
        </div>
        <div class="row ap-union-row">
          <span class="ap-logo">${logoImgHtml(entry.code, 64)}</span>
          <select class="ap-union">${UNIONS.map(u => `<option value="${u.code}" ${u.code === entry.code ? "selected" : ""}>${u.code} - ${u.name}</option>`).join("")}</select>
          ${seasonSelectHtml("", "2026").replace('<select id="">', '<select class="ap-season">')}
        </div>
        <div class="row ap-club-row" style="display:none">
          <span class="ap-club-logo">${logoImgHtml(null, 64)}</span>
          <select class="ap-club-league"></select>
          <select class="ap-club-code"></select>
          ${seasonSelectHtml("", (tournamentOptions && tournamentOptions.club_default_season) || "2025").replace('<select id="">', '<select class="ap-club-season">')}
        </div>
        <div class="row">
          <button class="ap-random" type="button">Random</button>
          <button class="ap-go">Auto-draft</button>
        </div>`;
      const legendsCb = row.querySelector(".ap-legends");
      const clubCb = row.querySelector(".ap-club");
      const dreamTeamCb = row.querySelector(".ap-dream-team");
      const dtYearSel = row.querySelector(".ap-dt-year");
      const unionRow = row.querySelector(".ap-union-row");
      const clubRow = row.querySelector(".ap-club-row");
      const apLogo = row.querySelector(".ap-logo");
      const apUnionSel = row.querySelector(".ap-union");
      const apSeasonSel = row.querySelector(".ap-season");
      const apClubLogo = row.querySelector(".ap-club-logo");
      const apClubLeagueSel = row.querySelector(".ap-club-league");
      const apClubCodeSel = row.querySelector(".ap-club-code");
      const apClubSeasonSel = row.querySelector(".ap-club-season");
      apUnionSel.onchange = () => { apLogo.innerHTML = logoImgHtml(apUnionSel.value, 64); };
      const refreshApClubsForLeague = () => {
        const league = CLUB_LEAGUES.find(l => l.key === apClubLeagueSel.value);
        const clubs = league ? league.clubs : [];
        apClubCodeSel.innerHTML = clubs.map(c => `<option value="${c.code}">${c.name}</option>`).join("");
        apClubLogo.innerHTML = logoImgHtml(apClubCodeSel.value, 64);
      };
      if (CLUB_LEAGUES.length) {
        apClubLeagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
        refreshApClubsForLeague();
      }
      apClubLeagueSel.onchange = refreshApClubsForLeague;
      apClubCodeSel.onchange = () => { apClubLogo.innerHTML = logoImgHtml(apClubCodeSel.value, 64); };
      clubCb.onchange = () => {
        unionRow.style.display = clubCb.checked ? "none" : (legendsCb.checked ? "none" : "");
        clubRow.style.display = clubCb.checked ? "" : "none";
        if (clubCb.checked) {
          legendsCb.checked = false;
          if (dreamTeamCb) { dreamTeamCb.checked = false; dtYearSel.style.display = "none"; }
        }
      };
      legendsCb.onchange = () => {
        unionRow.style.display = (legendsCb.checked || clubCb.checked) ? "none" : "";
        if (legendsCb.checked) {
          clubCb.checked = false; clubRow.style.display = "none";
          if (dreamTeamCb) { dreamTeamCb.checked = false; dtYearSel.style.display = "none"; }
        }
      };
      if (dreamTeamCb) {
        api("/api/dream_team/years").then(res => {
          dtYearSel.innerHTML = res.years.map(y => `<option value="${y}">${y}</option>`).join("");
        });
        dreamTeamCb.onchange = () => {
          dtYearSel.style.display = dreamTeamCb.checked ? "" : "none";
          if (dreamTeamCb.checked) {
            unionRow.style.display = "none"; clubRow.style.display = "none";
            legendsCb.checked = false; clubCb.checked = false;
          } else if (!clubCb.checked && !legendsCb.checked) { unionRow.style.display = ""; }
        };
      }
      row.querySelector(".ap-random").onclick = () => {
        if (clubCb.checked) {
          apClubLeagueSel.selectedIndex = Math.floor(Math.random() * apClubLeagueSel.options.length);
          refreshApClubsForLeague();
          apClubCodeSel.selectedIndex = Math.floor(Math.random() * apClubCodeSel.options.length);
          apClubSeasonSel.selectedIndex = Math.floor(Math.random() * apClubSeasonSel.options.length);
          apClubLogo.innerHTML = logoImgHtml(apClubCodeSel.value, 64);
        } else {
          apUnionSel.selectedIndex = Math.floor(Math.random() * apUnionSel.options.length);
          apSeasonSel.selectedIndex = Math.floor(Math.random() * apSeasonSel.options.length);
          apLogo.innerHTML = logoImgHtml(apUnionSel.value, 64);
        }
      };
      row.querySelector(".ap-go").onclick = () => {
        const useLegends = legendsCb.checked;
        const dreamTeamYear = dreamTeamCb && dreamTeamCb.checked ? dtYearSel.value : null;
        const code = clubCb.checked ? apClubCodeSel.value : row.querySelector(".ap-union").value;
        const season = clubCb.checked ? apClubSeasonSel.value : row.querySelector(".ap-season").value;
        runAutoDraftFromPicker(code, season, useLegends, dreamTeamYear);
      };
      updateTournamentRunHint();
    }

    if (entry.forceMode === "auto_pick") {
      renderAutoPicker();
    } else if (entry.forceMode === "auto") {
      autoPromises.push(runAutoDraft());
    } else if (entry.forceMode === "manual") {
      startManualDraft();
    } else {
      row.innerHTML = `
        <div class="row">
          <strong>${name}</strong>
          <button data-act="auto">Auto-draft (recommended)</button>
          <button data-act="manual">Draft yourself</button>
        </div>`;
      row.querySelector('[data-act="auto"]').onclick = runAutoDraft;
      row.querySelector('[data-act="manual"]').onclick = startManualDraft;
    }
  }

  if (fullyAuto && autoPromises.length) {
    // "None" was chosen on the pre-step: once every team has finished
    // auto-drafting itself, run the tournament straight through with no
    // further clicks needed - this is the whole point of picking no team
    // at all ("turnuvayı direkt simüle etsin").
    await Promise.all(autoPromises);
    // Pre-step ran (this is the only path `fullyAuto` is ever true on), so
    // the real "Run tournament" action is the combined button, not the
    // old standalone "t-run" one.
    const runBtn = document.getElementById("t-run-combined") || document.getElementById("t-run");
    if (runBtn) runBtn.click();
  }
}

function updateTournamentRunHint() {
  const hint = document.getElementById("t-run-hint");
  if (!hint) return;
  const missing = Object.entries(tournamentBuilders)
    .filter(([, b]) => !b.teamId && !b.squadPlayerIds)
    .map(([name]) => name);
  setStatus(hint, missing.length ? `Still need: ${missing.join(", ")}` : "All teams ready.", missing.length > 0);
  updateMyTeamSelect();
}

// The "Which team is mine?" dropdown is (re)built from tournamentBuilders'
// *current* keys every time a team panel changes - buildTournamentTeamPanels
// clears tournamentBuilders and refills it asynchronously as each team gets
// auto-drafted/drafted/loaded, so populating this dropdown only once, right
// after the panels are first rendered, would always see it empty.
function updateMyTeamSelect() {
  const sel = document.getElementById("t-my-team");
  if (!sel) return;
  const previous = sel.value;
  const teamNames = Object.keys(tournamentBuilders);
  sel.innerHTML = `<option value="">(none - just simulate)</option>` +
    teamNames.map(n => `<option value="${n}">${n}</option>`).join("");
  if (teamNames.includes(previous)) {
    sel.value = previous;
  } else if (window.__tournamentPreselectedMyTeam && teamNames.includes(window.__tournamentPreselectedMyTeam)) {
    // Carries forward the "Which team is yours?" pre-step's own choice
    // (`buildTournamentTeamPanels`) so the user doesn't have to pick the
    // same team twice.
    sel.value = window.__tournamentPreselectedMyTeam;
  }
}

function tournamentRunBody(params) {
  const team_ids = {};
  const squad_player_ids = {};
  for (const [name, builder] of Object.entries(tournamentBuilders)) {
    if (builder.squadPlayerIds) { squad_player_ids[name] = builder.squadPlayerIds; }
    else if (builder.teamId) { team_ids[name] = builder.teamId; }
    else { throw new Error(`Finish setting up team "${name}" first.`); }
  }
  const seedRaw = document.getElementById("t-seed").value;
  const body = {type: params.type, team_ids, squad_player_ids, seed: seedRaw ? parseInt(seedRaw, 10) : null};
  if (params.type === "real") { body.key = params.key; body.season = params.season; }
  if (params.type === "real_club") { body.league = params.league; body.season = params.season; }
  if (params.type === "world_cup_2027") { body.fixture_mode = document.getElementById("t-wc-mode").value; }
  if (params.type === "historical_world_cup") { body.year = params.year; }
  if (params.type === "historical_six_nations") { body.year = params.year; }
  if (params.type === "historical_rugby_championship") { body.year = params.year; }
  if (params.type === "custom") {
    body.format = document.getElementById("t-custom-format").value;
    body.pool_count = parseInt(document.getElementById("t-custom-pools").value || "2", 10);
  }
  return body;
}

function renderTournamentRunArea(params) {
  // Re-called once the "Which team is yours?" pre-step's own "Continue"
  // resolves (see `buildTournamentTeamPanels`) - at the time this first
  // runs (synchronously right after `buildTournamentTeamPanels`, same
  // call site), the pre-step hasn't been answered yet, so the simplified
  // one-button UI below can't be shown until then. Stashed here so that
  // later call knows which params to rebuild with.
  window.__tournamentRunParams = params;
  const area = document.getElementById("tournament-run-area");
  const teamNames = Object.keys(tournamentBuilders);
  // The "Which team is yours?" pre-step (`buildTournamentTeamPanels`)
  // already asked this up front for every mode except Custom Tournament
  // (which has its own separate "how many will you draft yourself" setup
  // instead, so it never runs that pre-step) - showing a SECOND "which
  // team is mine" picker down here was pure redundancy, the user's own
  // reported feedback. When the pre-step DID run, `t-my-team` is a
  // hidden, auto-filled field (still read by `tournamentRunBody`'s own
  // existing logic, nothing else needs to change) instead of a second
  // visible control, and the two separate "Run tournament"/"Play my
  // matches" buttons collapse into the one real action the pre-step's own
  // choice already implies.
  const mode = window.__tournamentPreStepMode;
  const wideSplitHtml = `
    <div class="wide-split">
      <div class="wide-split-main">
        <div id="tournament-stage-banner"></div>
        <div id="tournament-live-area"></div>
      </div>
      <div class="wide-split-side" id="tournament-progress"></div>
    </div>`;

  if (mode === "pending") {
    // Pre-step is showing above, not answered yet - no run controls at
    // all until it is (this is the exact fix for the bug report: the old
    // full controls used to render here too, at the very same time as
    // the pre-step, before "Continue" was ever clicked).
    area.innerHTML = `
      <div class="row"><span class="muted">Pick your team above (or "none"), then Continue.</span></div>
      ${wideSplitHtml}`;
    return;
  }

  area.innerHTML = mode === "answered" ? `
    <div class="row">
      <label class="muted">Seed (optional): <input type="number" id="t-seed" style="width:90px"></label>
      <button id="t-run-combined">${window.__tournamentPreselectedMyTeam ? "Start tournament" : "Run tournament"}</button>
      <select id="t-my-team" style="display:none"></select>
      <span class="muted" id="t-run-hint"></span>
      <span class="muted" id="t-run-status"></span>
    </div>
    ${wideSplitHtml}` : `
    <div class="row">
      <label class="muted">Seed (optional): <input type="number" id="t-seed" style="width:90px"></label>
      <button id="t-run">Run tournament</button>
      <label class="muted">Which team is mine?
        <select id="t-my-team">
          <option value="">(none - just simulate)</option>
          ${teamNames.map(n => `<option value="${n}">${n}</option>`).join("")}
        </select>
      </label>
      <button id="t-run-interactive">Play my matches</button>
      <span class="muted" id="t-run-hint"></span>
      <span class="muted" id="t-run-status"></span>
    </div>
    ${wideSplitHtml}`;
  updateTournamentRunHint();

  const runPlain = async () => {
    const status = document.getElementById("t-run-status");
    document.getElementById("tournament-live-area").innerHTML = "";
    let body;
    try {
      body = tournamentRunBody(params);
    } catch (e) {
      showError(status, e.message);
      return;
    }
    setStatus(status, "running...");
    try {
      const report = await api("/api/tournament/run", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
      });
      setSetupSectionsVisible(false);
      document.getElementById("tournament-run-area").classList.add("hidden");
      const myTeamSel = document.getElementById("t-my-team");
      const myTeam = (myTeamSel && myTeamSel.value) || window.__tournamentPreselectedMyTeam || null;
      maybeAwardTrophy(report, window.__tournamentRunParams, myTeam);
      renderTournamentReport(report);
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  const runInteractive = async () => {
    const status = document.getElementById("t-run-status");
    document.getElementById("tournament-report").innerHTML = "";
    let body;
    try {
      body = tournamentRunBody(params);
    } catch (e) {
      showError(status, e.message);
      return;
    }
    const myTeam = document.getElementById("t-my-team").value || null;
    body.my_team = myTeam;
    setStatus(status, "starting tournament...");
    setSetupSectionsVisible(false);
    try {
      const state = await api("/api/tournament/start", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
      });
      handleTournamentSessionState(state, status, myTeam);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  if (mode === "answered") {
    // Directly sets the one value this hidden field actually needs,
    // rather than `updateMyTeamSelect()`'s own team-name-validated
    // rebuild (which depends on `tournamentBuilders` already being
    // populated - not yet true the moment this runs, right as "Continue"
    // is clicked, before `renderTeamPanelsForEntries` has registered
    // anyone).
    const hiddenSel = document.getElementById("t-my-team");
    if (window.__tournamentPreselectedMyTeam) {
      hiddenSel.innerHTML = `<option value="${window.__tournamentPreselectedMyTeam}" selected>${window.__tournamentPreselectedMyTeam}</option>`;
    }
    document.getElementById("t-run-combined").onclick = window.__tournamentPreselectedMyTeam ? runInteractive : runPlain;
    return;
  }

  document.getElementById("t-run").onclick = runPlain;
  document.getElementById("t-run-interactive").onclick = runInteractive;
}

// Drives an interactive tournament session forward: shows the live-match
// UI (same `renderLiveMatchState` the single-friendly live match uses)
// whenever the session is paused on the user's own fixture, resumes the
// tournament once that match is finished, and keeps doing so - fully
// auto-simming everyone else's matches in between, invisibly, on the
// server - until the session reports "finished" (or "error").
// A collapsible section: starts collapsed (`open` false) unless noted
// otherwise, clicking the header toggles it - so a long-running tournament's
// standings/results don't all dump on screen at once.
function collapsibleHtml(id, title, bodyHtml, open) {
  return `
    <div class="collapsible-header" data-collapsible="${id}">
      <span>${title}</span><span class="chevron" data-chevron="${id}">${open ? "▾" : "▸"}</span>
    </div>
    <div class="collapsible-body ${open ? "" : "hidden"}" id="collapsible-body-${id}">${bodyHtml}</div>`;
}

function wireCollapsibles(box) {
  box.querySelectorAll("[data-collapsible]").forEach(header => {
    header.onclick = () => {
      const id = header.dataset.collapsible;
      const body = document.getElementById(`collapsible-body-${id}`);
      const chevron = box.querySelector(`[data-chevron="${id}"]`);
      const nowOpen = body.classList.toggle("hidden") === false;
      if (chevron) chevron.textContent = nowOpen ? "▾" : "▸";
    };
  });
}

// FM-style tab switching (the user's own reported feedback: a stack of
// independently-opening collapsibles that could ALL be open at once was
// the wrong metaphor for these groups - a button bar where exactly one
// section shows at a time, replacing whichever was showing before, same
// as clicking a top-of-screen button in a Football Manager-style UI). A
// single `groupId` lets several tab groups coexist on the same screen
// without clashing. No tab is shown until one is clicked - same "closed
// by default" convention the collapsibles it replaces already used, so
// nothing bulky appears unasked for.
function tabGroupHtml(groupId, tabs) {
  const buttons = tabs.map((t, i) => `<button class="tab-btn" data-tabgroup="${groupId}" data-tab="${t.id}">${t.label}</button>`).join("");
  const bodies = tabs.map(t => `<div class="tab-body hidden" data-tabgroup="${groupId}" data-tab-body="${t.id}">${t.bodyHtml}</div>`).join("");
  return `<div class="tab-row">${buttons}</div><div class="tab-content">${bodies}</div>`;
}

function wireTabGroups(container) {
  const groupIds = new Set();
  container.querySelectorAll("[data-tabgroup]").forEach(el => groupIds.add(el.dataset.tabgroup));
  groupIds.forEach(groupId => {
    const buttons = container.querySelectorAll(`.tab-btn[data-tabgroup="${groupId}"]`);
    const bodies = container.querySelectorAll(`.tab-body[data-tabgroup="${groupId}"]`);
    buttons.forEach(btn => {
      btn.onclick = () => {
        const alreadyActive = btn.classList.contains("active");
        buttons.forEach(b => b.classList.remove("active"));
        bodies.forEach(b => b.classList.add("hidden"));
        if (!alreadyActive) {
          btn.classList.add("active");
          bodies.forEach(b => { if (b.dataset.tabBody === btn.dataset.tab) b.classList.remove("hidden"); });
        }
      };
    });
  });
}

// Shared by the interactive tournament's live progress view and the final
// (interactive AND non-interactive /api/tournament/run) report - every
// injury recorded so far, which team, which match (links to that match's
// full report the same way "Results so far" rows already do).
// "Expected out": at the moment the injury happened, this many of that
// team's matches (this match itself doesn't count); 0 ("knock") means it
// never actually cost them a match. See `engine/match_engine.py`'s
// INJURY_SEVERITY_TIERS for the honest, documented severity table this
// number comes from - never a continuous/invented recovery estimate.
function layoffText(matches) {
  if (matches === undefined || matches === null) return "";
  return matches > 0 ? `out ${matches} match${matches === 1 ? "" : "es"}` : "played through";
}

function injuryReportTable(injuryReport) {
  const rows = injuryReport.map(inj => {
    // `matches_remaining` is LIVE (as of right now, in this tournament's
    // current state) - can be less than `layoff_matches` (the original
    // tier roll) if further matches have already been played since the
    // injury happened; it's only present when the server had a running
    // tournament's availability ledger to read it from (see
    // `_injury_report_json` in webapp.py).
    const remaining = inj.matches_remaining;
    const statusText = remaining === undefined
      ? layoffText(inj.layoff_matches)
      : (remaining > 0 ? `out for ${remaining} more match${remaining === 1 ? "" : "es"}` : "available now");
    return `
    <tr><td>${inj.minute}'</td><td>${inj.team}</td><td>${inj.player}</td><td>${inj.position}</td>
    <td>${inj.type || ""}</td><td>${inj.severity || ""}</td><td>${statusText}</td>
    <td>${matchLink({home: inj.home, away: inj.away, scoreline: inj.scoreline, match_id: inj.match_id})}</td></tr>`;
  }).join("");
  return `<table class="stats">
    <tr><th>Minute</th><th>Team</th><th>Player</th><th>Position</th><th>Type</th><th>Severity</th><th>Status</th><th>Match</th></tr>
    ${rows}</table>`;
}

// Tournament-wide card report - same convention as `injuryReportTable`
// above. A red card's `matches_remaining` (only present when the server
// had a running tournament's availability ledger) is a LIVE countdown of
// the next-match suspension it costs - see `_card_report_json` in
// webapp.py. A yellow card never gets a "status" at all: it doesn't carry
// any tournament-level suspension (see README/`tournament/availability.py`).
function cardReportTable(cardReport) {
  const rows = cardReport.map(c => {
    let statusText = "";
    if (c.card_type === "red") {
      const remaining = c.matches_remaining;
      statusText = remaining === undefined
        ? "misses next match"
        : (remaining > 0 ? `out for ${remaining} more match${remaining === 1 ? "" : "es"}` : "available now");
    }
    const cardText = c.card_type === "red"
      ? (c.escalated_second_yellow ? "Red (2nd yellow)" : "Red")
      : "Yellow";
    return `
    <tr><td>${c.minute}'</td><td>${c.team}</td><td>${c.player}</td>
    <td>${cardText}</td><td>${statusText}</td>
    <td>${matchLink({home: c.home, away: c.away, scoreline: c.scoreline, match_id: c.match_id})}</td></tr>`;
  }).join("");
  return `<table class="stats">
    <tr><th>Minute</th><th>Team</th><th>Player</th><th>Card</th><th>Status</th><th>Match</th></tr>
    ${rows}</table>`;
}

// World-Rugby-style team rankings movement (see `tournament/rankings.py`) -
// "change" is net movement versus that team's starting `WR_RANKING_SEED`/
// default baseline point value, not just within this one tournament -
// for a shared Season-mode tracker this reflects the whole season so far.
function teamFormTable(teamForm, isHistoricalNeutral) {
  const caveat = isHistoricalNeutral
    ? `<p class="muted">Historical replay - every team starts LEVEL here (no real World Rugby
        ranking exists for this era; the system itself only began in October 2003, and no
        reliable per-date historical snapshot exists for later years either). The numbers below
        show rating movement DURING this replay only, never a real historical rank.</p>`
    : "";
  const rows = teamForm.map(row => {
    const changeText = row.change > 0 ? `+${row.change}` : `${row.change}`;
    const changeClass = row.change > 0 ? "positive" : (row.change < 0 ? "negative" : "");
    return `
    <tr><td>${logoImgHtml(row.team, 18)}${row.team}</td><td>${row.rating}</td>
    <td class="${changeClass}">${changeText}</td>
    <td>${row.wins}-${row.draws}-${row.losses}</td></tr>`;
  }).join("");
  return `${caveat}<table class="stats">
    <tr><th>Team</th><th>Rating</th><th>Change</th><th>W-D-L</th></tr>
    ${rows}</table>`;
}

function renderTournamentProgress(resultsSoFar, progress, injuryReport, cardReport, teamForm, isHistoricalNeutral) {
  const box = document.getElementById("tournament-progress");
  if (!box) return;
  if ((!resultsSoFar || !resultsSoFar.length) && !progress) { box.innerHTML = ""; return; }

  let html = "";
  if (progress && progress.stage) {
    html += `<h4>Current stage: ${progress.stage}</h4>`;
  }
  const tabs = [];
  if (progress && progress.standings) {
    tabs.push({id: "standings", label: "Standings", bodyHtml: standingsTable(progress.standings)});
  }
  if (progress && progress.pools) {
    const poolsHtml = Object.entries(progress.pools).map(([name, rows]) =>
      `<p class="muted">${name}:</p>${standingsTable(rows)}`).join("");
    tabs.push({id: "pools", label: "Pool standings", bodyHtml: poolsHtml});
  }
  if (progress && progress.bracket && progress.bracket.length) {
    const bracketHtml = progress.bracket.map(rnd => `
      <p class="muted">${rnd.stage}:</p>
      ${rnd.matches.map(m => `<div>${m.home} ${matchLink(m)} ${m.away}</div>`).join("")}
    `).join("");
    tabs.push({id: "bracket", label: "Knockout bracket", bodyHtml: bracketHtml});
  }
  if (resultsSoFar && resultsSoFar.length) {
    const rows = resultsSoFar.map(m => `<tr><td>${m.home}</td><td>${matchLink(m)}</td><td>${m.away}</td></tr>`).join("");
    const resultsHtml = `<table class="stats"><tr><th>Home</th><th>Score</th><th>Away</th></tr>${rows}</table>`;
    tabs.push({id: "results", label: `Results so far (${resultsSoFar.length})`, bodyHtml: resultsHtml});
  }
  if (injuryReport && injuryReport.length) {
    tabs.push({id: "injuries", label: `Injury report (${injuryReport.length})`, bodyHtml: injuryReportTable(injuryReport)});
  }
  if (cardReport && cardReport.length) {
    tabs.push({id: "cards", label: `Card report (${cardReport.length})`, bodyHtml: cardReportTable(cardReport)});
  }
  if (teamForm && teamForm.length) {
    tabs.push({id: "form", label: "Team form", bodyHtml: teamFormTable(teamForm, isHistoricalNeutral)});
  }
  html += tabGroupHtml("tournament-sidebar", tabs);
  html += `<div id="tournament-match-detail-live"></div>`;
  box.innerHTML = html;
  wireTabGroups(box);
  box.querySelectorAll(".match-link").forEach(btn => {
    btn.onclick = () => showMatchDetail(btn.dataset.matchId, "tournament-match-detail-live");
  });
}

// Drives an interactive tournament session forward: shows the live-match
// UI (same `renderLiveMatchState` the single-friendly live match uses)
// whenever the session is paused on the user's own fixture, resumes the
// tournament once the user explicitly asks to (so the just-finished
// match's full-time scoreline/events/stats stay on screen until they're
// done reviewing it, instead of being replaced the instant it ends) - and
// keeps doing so, fully auto-simming everyone else's matches in between,
// until the session reports "finished" (or "error"). `results_so_far`
// (every fixture resolved up to this point, mine and auto-simmed alike) is
// re-rendered into a persistent, always-visible feed on every state update.
function handleTournamentSessionState(state, status, myTeam) {
  const liveArea = document.getElementById("tournament-live-area");
  const banner = document.getElementById("tournament-stage-banner");
  renderTournamentProgress(state.results_so_far, state.progress, state.injury_report, state.card_report, state.team_form, state.rankings_are_historical_neutral);
  if (state.status === "error") {
    if (banner) banner.innerHTML = "";
    showError(status, "Error: " + state.error);
    return;
  }
  if (state.status === "finished") {
    if (banner) banner.innerHTML = "";
    setStatus(status, "");
    liveArea.innerHTML = "";
    // FM style: keep the setup/draft panels and the (now-empty) run-area
    // collapsed once the tournament is actually done - re-showing them here
    // was the exact bug report ("sonuçlar alttan gitmemiş"): the result
    // would render into #tournament-report, but a big, now-pointless wall
    // of team-draft panels stayed visible above it, pushing it down the
    // page. Restored only when the user picks a tournament type again
    // (`renderTournamentConfig`).
    setSetupSectionsVisible(false);
    const runArea = document.getElementById("tournament-run-area");
    if (runArea) runArea.classList.add("hidden");
    maybeAwardTrophy(state.report, window.__tournamentRunParams, myTeam);
    renderTournamentReport(state.report);
    return;
  }
  // paused: it's my_team's turn - play it out with the normal live-match UI.
  // Only my_team's own side gets a "Substitute..." control here - the
  // opponent is whichever auto-drafted/CPU side the tournament is
  // simulating, the user shouldn't be able to make their decisions for them.
  const mySide = myTeam === state.home ? "home" : myTeam === state.away ? "away" : null;
  const stageLabel = state.progress && state.progress.stage ? state.progress.stage : "this fixture";
  if (banner) {
    banner.innerHTML = `<h3>Now playing: ${stageLabel} - ${state.home} v ${state.away}</h3>`;
  }
  setStatus(status, `Your match (${stageLabel}): ${state.home} v ${state.away} - play it out below.`);
  renderLiveMatchState(state.live_match, (finishedState) => {
    // Match just finished - renderLiveMatchState rendered its full-time
    // scoreline/events/stats into #tournament-live-area itself (the explicit
    // `reportTargetId` below - without it, the finished report defaults to
    // the single-friendly-match screen's hidden "#report" div, leaving this
    // area with nothing in it but the "Continue tournament" button). Don't
    // auto-advance; wait for the user to say they're done looking at it.
    // Inserted at the TOP of the finished report, not appended after it -
    // the report's own events list can run long, and this action button
    // shouldn't need a scroll past all of it to be reached (user feedback:
    // "Continue season kısımları altta kalıyor onları üste almak lazım",
    // the identical issue for this tournament-mode sibling button).
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `<button id="t-continue-after-my-match">Continue tournament</button>`;
    liveArea.insertBefore(row, liveArea.firstChild);
    document.getElementById("t-continue-after-my-match").onclick = async () => {
      setStatus(status, "continuing tournament...");
      try {
        const next = await api(`/api/tournament/${state.session_id}/resume`, {method: "POST"});
        handleTournamentSessionState(next, status, myTeam);
      } catch (e) {
        showError(status, "Error: " + e.message);
      }
    };
  }, "tournament-live-area", mySide, "tournament-live-area");
}

function standingsTable(rows) {
  const body = rows.map(r => `
    <tr><td>${r.team}</td><td>${r.played}</td><td>${r.won}</td><td>${r.drawn}</td><td>${r.lost}</td>
    <td>${r.points_for}</td><td>${r.points_against}</td><td>${r.points_diff}</td><td>${r.table_points}</td></tr>`).join("");
  return `<table class="stats"><tr><th>Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th>PF</th><th>PA</th><th>+/-</th><th>Pts</th></tr>${body}</table>`;
}

function teamTournamentStatsTable(rows) {
  const body = rows.map(s => `
    <tr><td>${logoImgHtml(s.team, 18)}${s.team}</td><td>${s.played}</td><td>${s.tries}</td>
    <td>${s.penalty_goals}</td><td>${s.drop_goals}</td><td>${s.turnovers_won}</td>
    <td>${s.handling_errors}</td><td>${s.penalties_conceded}</td>
    <td>${s.yellow_cards}/${s.red_cards}</td><td>${s.avg_territory_pct}%</td>
    <td>${s.injuries}</td><td>${s.substitutions}</td></tr>`).join("");
  return `<table class="stats">
    <tr><th>Team</th><th>Played</th><th>Tries</th><th>Pens</th><th>DGs</th><th>Turnovers</th>
    <th>Errors</th><th>Pens conceded</th><th>Cards Y/R</th><th>Avg territory</th><th>Injuries</th><th>Subs</th></tr>
    ${body}</table>`;
}

function playerTournamentStatsTable(rows, showPosition) {
  const body = rows.map(s => `
    <tr>${showPosition ? `<td>${s.position || ""}</td>` : ""}
    <td>${logoImgHtml(s.team, 18)}${s.name}</td><td>${s.team}</td>
    <td>${s.points}</td><td>${s.tries}</td><td>${s.conversions}</td><td>${s.penalty_goals}</td>
    <td>${s.matches_started}</td><td>${s.average_performance}</td></tr>`).join("");
  return `<table class="stats">
    <tr>${showPosition ? "<th>Slot</th>" : ""}<th>Player</th><th>Team</th><th>Pts</th><th>Tries</th>
    <th>Conv</th><th>Pens</th><th>Starts</th><th>Avg performance</th></tr>
    ${body}</table>`;
}

async function showMatchDetail(matchId, targetId) {
  const box = document.getElementById(targetId);
  if (!box) return;
  box.innerHTML = `<span class="muted">loading...</span>`;
  try {
    const data = await api(`/api/match/${matchId}`);
    renderReport(data, targetId);
    box.scrollIntoView({behavior: "smooth", block: "start"});
  } catch (e) {
    box.innerHTML = `<span class="muted">Could not load match detail: ${e.message}</span>`;
  }
}

function matchLink(m) {
  // Every match - group, bracket, or plain result - carries a match_id
  // from the server, so any line can be clicked to see that match's full
  // minute-by-minute detail (same report as a single friendly).
  return `<button class="match-link" data-match-id="${m.match_id}">${m.scoreline}</button>`;
}

function renderTournamentReport(report) {
  const box = document.getElementById("tournament-report");
  let html = `<h3>${report.name}</h3><div id="tournament-match-detail"></div>`;
  if (report.champion) {
    html += `<div class="champion-banner">${logoImgHtml(report.champion, 48)}<span>Champion: <strong>${report.champion}</strong></span></div>`;
  }
  if (report.player_of_tournament) {
    const p = report.player_of_tournament;
    html += `<p><strong>Player of the Tournament:</strong> ${logoImgHtml(p.team, 20)}${p.name} ` +
      `(${p.team}, ${p.position || ""}) - avg performance ${p.average_performance} over ${p.matches_started} starts` +
      (p.played_late_stage ? " (played in the semi-final/final)" : "") + `</p>`;
  }
  // FM-style: every deeper section lives behind one tab row instead of a
  // stack of independently-expanding collapsibles - only the champion/
  // player-of-tournament banner above stays always-visible, same split as
  // the in-progress sidebar (renderTournamentProgress) already uses.
  const finalTabs = [];
  if (report.pools) {
    const poolsHtml = Object.entries(report.pools).map(([poolName, rows]) =>
      `<h4>${poolName}</h4>${standingsTable(rows)}`).join("");
    finalTabs.push({id: "final-pools", label: "Final pool standings", bodyHtml: poolsHtml});
  }
  if (report.standings) {
    finalTabs.push({id: "final-standings", label: "Final standings", bodyHtml: standingsTable(report.standings)});
  }
  if (report.bracket && report.bracket.length) {
    const bracketHtml = report.bracket.map(rnd =>
      `<h4>${rnd.stage}</h4>` + rnd.matches.map(m => `<div>${matchLink(m)}</div>`).join("")).join("");
    finalTabs.push({id: "final-bracket", label: "Knockout bracket", bodyHtml: bracketHtml});
  }
  if (report.team_stats && report.team_stats.length) {
    finalTabs.push({id: "final-team-stats", label: "Team tournament stats", bodyHtml: teamTournamentStatsTable(report.team_stats)});
  }
  if (report.top_scorers && report.top_scorers.length) {
    finalTabs.push({id: "final-top-scorers", label: "Tournament top scorers", bodyHtml: playerTournamentStatsTable(report.top_scorers, false)});
  }
  if (report.team_of_tournament && report.team_of_tournament.length) {
    const totHtml = `<p class="muted">Best average performance per starting slot across every match played -
      quality at the position they started in, plus a bonus for whatever they personally scored
      that match (see README: this is a heuristic, the engine doesn't track per-player
      tackles/metres).</p>
      ${teamOfTournamentPitchHtml(report.team_of_tournament, "final-tot")}
      ${playerTournamentStatsTable(report.team_of_tournament, true)}`;
    finalTabs.push({id: "final-team-of-tournament", label: "Team of the Tournament", bodyHtml: totHtml});
  }
  const resultsHtml = report.results.map(r => `<div>${matchLink(r)}</div>`).join("");
  finalTabs.push({id: "final-all-results", label: "All results", bodyHtml: resultsHtml});
  if (report.injury_report && report.injury_report.length) {
    finalTabs.push({id: "final-injuries", label: `Injury report (${report.injury_report.length})`, bodyHtml: injuryReportTable(report.injury_report)});
  }
  if (report.card_report && report.card_report.length) {
    finalTabs.push({id: "final-cards", label: `Card report (${report.card_report.length})`, bodyHtml: cardReportTable(report.card_report)});
  }
  if (report.team_form && report.team_form.length) {
    finalTabs.push({id: "final-form", label: "Team form / rankings", bodyHtml: teamFormTable(report.team_form, report.rankings_are_historical_neutral)});
  }
  html += tabGroupHtml("final-report", finalTabs);
  // The downloadable HTML snapshot button is deliberately not rendered
  // here either (same "remove the button, keep the mechanism" decision as
  // `renderReport`'s single-match report) - `downloadHtmlSnapshot` stays
  // callable for a future re-add.
  box.innerHTML = html;
  wireTabGroups(box);

  box.querySelectorAll(".match-link").forEach(btn => {
    const originalText = btn.textContent;
    btn.onclick = async () => {
      btn.textContent = "loading...";
      try {
        const data = await api(`/api/match/${btn.dataset.matchId}`);
        renderReport(data, "tournament-match-detail");
        document.getElementById("tournament-match-detail").scrollIntoView({behavior: "smooth", block: "start"});
      } catch (e) {
        alert("Could not load match detail: " + e.message);
      } finally {
        btn.textContent = originalText;
      }
    };
  });
}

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
  navTo("screen-draft-pool", "Draft mode", () => showScreen("screen-draft-pool"));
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
    ${seasonSelectHtml("draft-club-season")}
    <button id="draft-club-random" type="button">Random</button>
    <button id="draft-club-add">Add this club's pool</button>`;
  const draftClubLeagueSel = document.getElementById("draft-club-league");
  const draftClubCodeSel = document.getElementById("draft-club-code");
  const draftClubSeasonSel = document.getElementById("draft-club-season");
  const draftClubLogo = document.getElementById("draft-club-logo");
  const updateDraftClubLogo = () => { draftClubLogo.innerHTML = logoImgHtml(draftClubCodeSel.value, 28); };
  const refreshDraftClubsForLeague = () => {
    const league = CLUB_LEAGUES.find(l => l.key === draftClubLeagueSel.value);
    const clubs = league ? league.clubs : [];
    draftClubCodeSel.innerHTML = clubs.map(c => `<option value="${c.code}">${c.name}</option>`).join("");
    updateDraftClubLogo();
  };
  if (CLUB_LEAGUES.length) {
    draftClubLeagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
    refreshDraftClubsForLeague();
  }
  draftClubLeagueSel.onchange = refreshDraftClubsForLeague;
  draftClubCodeSel.onchange = updateDraftClubLogo;
  const chosenClubSquads = []; // [{code, season}]
  document.getElementById("draft-club-random").onclick = () => {
    draftClubLeagueSel.selectedIndex = Math.floor(Math.random() * draftClubLeagueSel.options.length);
    refreshDraftClubsForLeague();
    draftClubCodeSel.selectedIndex = Math.floor(Math.random() * draftClubCodeSel.options.length);
    draftClubSeasonSel.selectedIndex = Math.floor(Math.random() * draftClubSeasonSel.options.length);
    updateDraftClubLogo();
  };
  const renderClubList = () => {
    clubListBox.innerHTML = chosenClubSquads.length
      ? "Added: " + chosenClubSquads.map(c => `${logoImgHtml(c.code, 16)}${c.code} ${c.season}`).join(", ")
      : "";
  };
  document.getElementById("draft-club-add").onclick = () => {
    if (!draftClubCodeSel.value) return;
    chosenClubSquads.push({code: draftClubCodeSel.value, season: draftClubSeasonSel.value});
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
      await startLiveMatch(
        draftHumanBuilder.teamId, draftAiTeamId, seed, "draft-live-match-area", watchOnly ? "none" : "home", "draft-report", undefined,
        watchOnly ? [] : [draftHumanBuilder.name],
      );
      setStatus(status, "");
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };

  document.getElementById("draft-mc-run").onclick = async () => {
    const status = document.getElementById("draft-mc-status");
    const n = parseInt(document.getElementById("draft-mc-runs").value, 10) || 100;
    setStatus(status, `simulating ${n} matches...`);
    document.getElementById("draft-mc-report").innerHTML = "";
    try {
      const data = await api("/api/match/monte_carlo", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({home_team_id: draftHumanBuilder.teamId, away_team_id: draftAiTeamId, n}),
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
  navTo("screen-season", "Season mode", () => showScreen("screen-season"));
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
          // "Orijinal kadro ile oyna" - no drafting at all: the user's
          // squad is their club's own full real pool, exactly like every
          // AI club already plays with - one single `/api/season/start`
          // call (with `my_team` right away) does everything, the normal
          // AI-AI transfer market still runs on top server-side.
          const state = await api("/api/season/start", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({team_kind: "club", club_code: clubCode, year, my_team: seasonNation, squad_mode: "original"}),
          });
          seasonSessionId = state.session_id;
          renderSeasonBlocksList(state, clubCode, seasonNation);
          document.getElementById("season-setup-area").style.display = "none";
          document.getElementById("season-blocks-area").style.display = "none";
          setStatus(status, `Playing with ${seasonNation}'s own real squad - season running below.`);
          handleSeasonSessionState(state);
          return;
        }
        const aiSquadMode = document.querySelector('input[name="season-ai-squad-mode"]:checked').value;
        seasonAiSquadMode = aiSquadMode;
        const data = await api("/api/season/start", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({team_kind: "club", club_code: clubCode, year}),
        });
        // Summer transfer window (Phase 1): own squad (with heuristic
        // salary/contract) + every other club's free agents across all 4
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
        if (window_._negotiationFreeAgents) {
          wireNegotiationButtons(transferInfoBox, window_._negotiationFreeAgents, {
            capRoomGetter: () => window_.cap_room,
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

function wireNegotiationButtons(container, players, {capRoomGetter, isInContract = false, buyOutByName = {}, onAccepted}) {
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
        const result = await api("/api/season/transfer_negotiate", {
          method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
        });
        if (result.accepted) {
          setStatus(status, `Kabul edildi (${Math.round(offerSalary).toLocaleString()})`);
          onAccepted(player, offerSalary, result);
        } else if (result.counter_offer != null) {
          setStatus(status, `Reddedildi - karşı teklif: ${Math.round(result.counter_offer).toLocaleString()}`);
          input.value = Math.round(result.counter_offer);
        } else {
          showError(status, result.reason || "Reddedildi");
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
      `<p class="muted">Teklifin piyasa değerine göre kabul/ret/karşı teklif gelir - kabul edilirse oyuncu
        kadro havuzunda zaten mevcut, aşağıdaki kadro ekranından seçebilirsin.</p>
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
      `<p class="muted">Bu oyuncular hâlâ kontratlı - kalan kontrat bedeli (buy-out) sabittir, pazarlık edilen
        sadece yeni maaş teklifi. Kabul edilirse oyuncu kadro havuzuna eklenir.</p>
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
  function updateCapPanel() {
    if (seasonTeamKindActive !== "club" || !seasonTransferWindow || !capPanel) {
      if (capPanel) capPanel.innerHTML = "";
      return;
    }
    const poolById = Object.fromEntries(planData.pool.map(p => [p.id, p]));
    const draftedIds = seasonBuilder
      ? Array.from(new Set([...Object.values(seasonBuilder.slots), ...Array.from(seasonBuilder.bench)]))
      : [];
    const drafted = draftedIds.map(id => poolById[id]).filter(Boolean);
    const totalSalary = drafted.reduce((sum, p) => sum + (p.salary || 0), 0);
    const cap = seasonTransferWindow.cap || 0;
    const remaining = cap - totalSalary;
    const rows = [...drafted].sort((a, b) => (b.salary || 0) - (a.salary || 0)).map(p =>
      `<tr><td>${p.name}</td><td>${p.natural_position}</td><td>${Math.round(p.salary || 0).toLocaleString()}</td></tr>`
    ).join("");
    capPanel.innerHTML = collapsibleHtml(
      "season-cap-panel-box",
      `${seasonTransferWindow.league} cap: ${Math.round(totalSalary).toLocaleString()} / ${Math.round(cap).toLocaleString()} used`
      + (remaining < 0 ? ` - <strong style="color:#c0392b">${Math.round(-remaining).toLocaleString()} OVER CAP</strong>` : ` - ${Math.round(remaining).toLocaleString()} remaining`),
      `<table class="stats"><tr><th>Player</th><th>Position</th><th>Salary</th></tr>${rows || "<tr><td colspan=3 class=\"muted\">No players drafted yet.</td></tr>"}</table>`,
      true,
    );
    wireCollapsibles(capPanel);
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
  progressBox.querySelectorAll(".match-link").forEach(btn => {
    btn.onclick = () => showMatchDetail(btn.dataset.matchId, "season-progress");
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
        if (report.champion) {
          html += `<div class="champion-banner">${logoImgHtml(report.champion, 40)}<span>Champion: <strong>${report.champion}</strong></span></div>`;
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
  }, "season-live-area", mySide, "season-live-area");
}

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
// A big showcase image for a Classic Matches card (same visual size the
// Trophy Cabinet uses), but the LOGO for that match's own real edition/year
// where we have one (e.g. the real 2003 Rugby World Cup emblem), falling
// back to the competition's generic current logo - never a trophy photo,
// that's Trophy Cabinet-only per the user.
function classicLogoSrc(match) {
  const yearCode = match.tournament === "rwc" ? `rwc_${match.year}` : null;
  const genericCode = CLASSIC_GENERIC_LOGO_CODE_BY_TOURNAMENT[match.tournament] || null;
  return (yearCode && COMPETITION_LOGOS[yearCode])
    || (genericCode && COMPETITION_LOGOS[genericCode])
    || null;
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
      const state = await api("/api/match/live/start", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          home_team_id: homeTeamId, away_team_id: awayTeamId,
          decide_winner: !!match.must_have_winner,
          weather: (weather && weather.real_conditions) || "dry",
          pre_match: true, // see `renderPreMatchScreen`
        }),
      });
      setStatus(status, "");
      renderLiveMatchState(state, (finishedState) => {
        completeClassicMatch(match.id, finishedState.session_id);
      }, "classic-live-area", focusIsHome ? "home" : "away", "classic-live-area", false);
    } catch (e) {
      showError(status, "Error: " + e.message);
    }
  };
}

function classicObjectiveListHtml(items, passed) {
  if (!items.length) return "<p class=\"muted\">(none in this mode)</p>";
  return `<ul>${items.map(o => `<li>${passed ? "✓" : "✗"} ${o.description}</li>`).join("")}</ul>`;
}

async function completeClassicMatch(matchId, sessionId) {
  const resultsBox = document.getElementById("classic-results-area");
  resultsBox.innerHTML = `<p class="muted">Grading against the real match's story...</p>`;
  try {
    const res = await api(`/api/classic_matches/${matchId}/complete`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({session_id: sessionId}),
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
          yAnchor = e.side === "right" ? 98 : 2;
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
        x: clamp(x0 + dx * xSign, 3, 147), y: clamp(yAnchor + dy, 2, 98),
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
      ballAt = {x: ballAt.x, y: clamp(ballAt.y + widen, 2, 98)};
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
    // always the same hardcoded slot.
    const DEFAULT_JUMP_POSITIONS = Object.keys(LINEOUT_LIFT_NEIGHBORS);
    let jumperPosition = DEFAULT_JUMP_POSITIONS[
      Math.floor(seededRandom01(`lineout-jump|${e.minute}|${e.team}`) * DEFAULT_JUMP_POSITIONS.length)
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
  const playersHtml = state.dots.map(d => {
    const key = experimentalDotKey(d.isHome, d.position);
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
  area.innerHTML = `
    <p><strong>${data.scoreline}</strong></p>
    <p class="muted" id="experimental-3d-event-text"></p>
    ${pitchSvgHtml("experimental-3d-pitch")}`;
  const dotsGroup = document.getElementById("experimental-3d-pitch-dots");

  const state = {
    homeName: data.home_name, awayName: data.away_name,
    homeLineup: data.home_lineup, awayLineup: data.away_lineup,
    dots: [
      ...data.home_lineup.map(slot => ({isHome: true, position: slot.position, name: slot.name})),
      ...data.away_lineup.map(slot => ({isHome: false, position: slot.position, name: slot.name})),
    ],
    events: (data.events || []).filter(e => e.zone && e.side),
    cursor: 0,
    current: {}, targets: {},
    eventTimer: null, rafId: null, sequenceTimers: [],
  };
  experimentalAnimState = state;

  if (state.events.length) {
    experimentalSnapToEvent(state, state.events[0]);
    for (const key of Object.keys(state.targets)) {
      state.current[key] = {x: state.targets[key].x, y: state.targets[key].y};
    }
    state.cursor = 1;
  }

  state.eventTimer = setInterval(() => {
    if (state.cursor >= state.events.length) {
      clearInterval(state.eventTimer);
      return;
    }
    experimentalApplyEvent(state, state.events[state.cursor]);
    state.cursor++;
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
    renderLiveMatchState(state, null, "experimental-3d-live-area", undefined, "experimental-3d-live-report", true);
  } catch (e) {
    showError(box, "Error: " + (e.message || e));
  }
}

async function enterExperimental3dMode() {
  navTo("screen-experimental-3d", "Animation test", () => showScreen("screen-experimental-3d"));
  const restartBtn = document.getElementById("experimental-3d-restart-btn");
  restartBtn.textContent = "Start test match";
  restartBtn.onclick = startExperimentalMatch;
  document.getElementById("experimental-3d-live-restart-btn").onclick = startExperimentalLiveMatch;
  document.getElementById("experimental-3d-area").innerHTML =
    `<p class="muted">Click "Start test match" above to run the dot-animation test.</p>`;
}

// ===================== Extras (Animation test + Trophy Cabinet) =====================

function enterExtrasMode() {
  navTo("screen-extras", "Extras", () => showScreen("screen-extras"));
  document.getElementById("extras-animation-test").onclick = enterExperimental3dMode;
  document.getElementById("extras-trophy-cabinet").onclick = enterTrophyCabinetMode;
}

// ---- Trophy Cabinet ----
// Real competitions Tournament mode can actually replay, one cabinet slot
// each - several Tournament-mode "types" can lift the SAME real trophy
// (e.g. a historical Six Nations replay and a real-fixture Six Nations
// replay are still the same real competition), so `kinds` lists every
// `tournamentRunBody` shape that counts toward this one slot. `logoCode`
// matches `COMPETITION_LOGOS`'s own keys (see `competition_logos.py`) -
// `null` for the 2 real competitions with no usable Wikipedia `logo =`
// field (Autumn Nations Series/Rugby Europe Championship - same honest
// "no image" fallback every other logo lookup in this project already
// uses). Season mode is deliberately NOT wired into this - out of scope
// for this pass (agreed with the user).
const TROPHY_CATALOG = [
  {id: "six_nations", name: "Six Nations"},
  {id: "rugby_championship", name: "Rugby Championship"},
  {id: "nations_championship", name: "Nations Championship"},
  {id: "autumn_nations_series", name: "Autumn Nations Series"},
  {id: "pacific_nations_cup", name: "Pacific Nations Cup"},
  {id: "rugby_europe_championship", name: "Rugby Europe Championship"},
  {id: "world_cup", name: "Rugby World Cup"},
  {id: "premiership", name: "Premiership Rugby"},
  {id: "top14", name: "Top 14"},
  {id: "urc", name: "United Rugby Championship"},
  {id: "super_rugby", name: "Super Rugby Pacific"},
  {id: "champions_cup", name: "European Champions Cup"},
  {id: "challenge_cup", name: "EPCR Challenge Cup"},
];

const TROPHY_STORAGE_KEY = "whatif_rugby_trophy_cabinet_v1";

function loadTrophyCabinet() {
  try {
    const raw = JSON.parse(localStorage.getItem(TROPHY_STORAGE_KEY)) || {};
    // Migrates the OLD shape (one single win object per trophy, earliest
    // year only - `{year, scoreline, team, wonAt}`) to the current shape
    // (every real year won, oldest first - `[{year, scoreline, team,
    // wonAt}, ...]`), per the user's own explicit request to show every
    // winning year, not just the first one. A cabinet saved before this
    // change still loads correctly instead of losing its one recorded win.
    const migrated = {};
    for (const [id, val] of Object.entries(raw)) {
      migrated[id] = Array.isArray(val) ? val : [val];
    }
    return migrated;
  } catch (e) {
    return {};
  }
}

function saveTrophyCabinet(data) {
  try {
    localStorage.setItem(TROPHY_STORAGE_KEY, JSON.stringify(data));
  } catch (e) {
    // localStorage unavailable (private browsing, quota, etc.) - the
    // cabinet just won't persist this session, never a broken page.
  }
}

// Maps a just-finished Tournament-mode run's own `tournamentRunBody`
// params back to the ONE trophy slot it counts toward, or `null` for a
// run this cabinet doesn't track (Custom Tournament has no fixed real
// identity to hang a trophy on).
function trophyIdForParams(params) {
  if (!params) return null;
  if (params.type === "real") {
    return TROPHY_CATALOG.some(t => t.id === params.key) ? params.key : null;
  }
  if (params.type === "real_club") {
    return TROPHY_CATALOG.some(t => t.id === params.league) ? params.league : null;
  }
  if (params.type === "world_cup_2027" || params.type === "historical_world_cup") return "world_cup";
  if (params.type === "historical_six_nations") return "six_nations";
  if (params.type === "historical_rugby_championship") return "rugby_championship";
  return null;
}

function trophyYearForParams(params) {
  if (params.type === "world_cup_2027") return "2027";
  if (params.year !== undefined && params.year !== null) return String(params.year);
  if (params.season !== undefined && params.season !== null) return String(params.season);
  return "";
}

// `report.champion` is already the real winner for every bracket/pool-
// knockout format (World Cup, Nations Championship's finals weekend);
// a plain round-robin report (Six Nations, a domestic league, ...) has no
// such field - the real champion there is just whoever tops the final
// standings table (`report.standings[0]`, already sorted by rank - see
// `_standings_json`).
function detectTrophyWin(report, myTeam) {
  if (!myTeam) return null;
  const champion = report.champion || (report.standings && report.standings.length ? report.standings[0].team : null);
  if (!champion || champion !== myTeam) return null;
  const myMatches = (report.results || []).filter(r => r.home === myTeam || r.away === myTeam);
  const scoreline = myMatches.length ? myMatches[myMatches.length - 1].scoreline : null;
  return {champion, scoreline};
}

function recordTrophyWin(trophyId, year, scoreline, teamName) {
  const data = loadTrophyCabinet();
  const wins = data[trophyId] || [];
  const yearKey = year || null;
  // Every real year this trophy was won gets its own entry (the user's
  // own explicit request: "2024 ve 2025'te kazandın... o yıllar ve o yıla
  // ait son maç yazsın") - one record per real year, so replaying the
  // same already-recorded year is a no-op rather than overwriting it.
  if (wins.some(w => w.year === yearKey)) return;
  wins.push({year: yearKey, scoreline, team: teamName, wonAt: Date.now()});
  wins.sort((a, b) => {
    const ay = parseInt(a.year, 10), by = parseInt(b.year, 10);
    if (isNaN(ay) && isNaN(by)) return 0;
    if (isNaN(ay)) return 1;
    if (isNaN(by)) return -1;
    return ay - by;
  });
  data[trophyId] = wins;
  saveTrophyCabinet(data);
}

// Called right before a finished Tournament-mode report is shown (both the
// non-interactive and the interactive "Play my matches" paths) - a no-op
// whenever there's no `myTeam` (nothing "we" could have won) or this run's
// type/key isn't one of `TROPHY_CATALOG`'s tracked real competitions.
function maybeAwardTrophy(report, params, myTeam) {
  try {
    const trophyId = trophyIdForParams(params);
    if (!trophyId || !myTeam) return;
    const win = detectTrophyWin(report, myTeam);
    if (win) recordTrophyWin(trophyId, trophyYearForParams(params), win.scoreline, myTeam);
  } catch (e) {
    // Trophy tracking is a bonus feature, never allowed to break the
    // actual tournament report it's piggybacking on.
  }
}

function enterTrophyCabinetMode() {
  navTo("screen-trophy-cabinet", "Trophy Cabinet", () => showScreen("screen-trophy-cabinet"));
  renderTrophyCabinet();
  document.getElementById("trophy-cabinet-reset-btn").onclick = () => {
    if (!confirm("Reset the whole Trophy Cabinet? This can't be undone.")) return;
    saveTrophyCabinet({});
    renderTrophyCabinet();
  };
}

// Every real year this trophy was won, as a single-row, horizontally
// scrollable strip (left/right arrow buttons, same row never wraps to a
// second line) - the user's own explicit request: several winning years
// shown side by side would break the trophy grid's own layout, so they
// scroll WITHIN one card's fixed footprint instead of growing it.
function trophyWinsHtml(wins, trophyId) {
  if (!wins || !wins.length) {
    return `<span class="card-desc muted">Not won yet</span>`;
  }
  const scrollerId = `trophy-scroll-${trophyId}`;
  const chips = wins.map(w => `
    <div class="trophy-win-chip">
      <span class="trophy-win-year">${w.year || "?"}</span>
      <span class="trophy-win-team muted">${w.team}</span>
      ${w.scoreline ? `<span class="trophy-win-score">${w.scoreline}</span>` : ""}
    </div>`).join("");
  const showArrows = wins.length > 1;
  return `
    <div class="trophy-wins">
      ${showArrows ? `<button type="button" class="trophy-scroll-btn" data-target="${scrollerId}" data-dir="-1" aria-label="Scroll left">&lsaquo;</button>` : ""}
      <div id="${scrollerId}" class="trophy-wins-scroller">${chips}</div>
      ${showArrows ? `<button type="button" class="trophy-scroll-btn" data-target="${scrollerId}" data-dir="1" aria-label="Scroll right">&rsaquo;</button>` : ""}
    </div>`;
}

function renderTrophyCabinet() {
  const grid = document.getElementById("trophy-cabinet-grid");
  const data = loadTrophyCabinet();
  grid.innerHTML = TROPHY_CATALOG.map(t => {
    const wins = data[t.id];
    const won = wins && wins.length;
    // A real trophy PHOTO wins over the competition crest wherever we
    // have one confirmed (data/sources/trophy_images.py) - falls back to
    // the crest for the competitions with no verified real trophy photo.
    const imgSrc = TROPHY_IMAGES[t.id] || COMPETITION_LOGOS[t.id];
    const imgHtml = imgSrc
      ? `<img src="${imgSrc}" alt="" style="width:100%;max-width:220px;height:160px;object-fit:contain;${won ? "" : "filter:grayscale(100%) brightness(0.35);opacity:0.55;"}">`
      : `<span class="logo-ph" style="display:inline-block;width:220px;height:160px"></span>`;
    return `
      <div class="card" style="align-items:center;text-align:center;cursor:default">
        ${imgHtml}
        <span class="card-title">${t.name}</span>
        ${trophyWinsHtml(wins, t.id)}
      </div>`;
  }).join("");
  applyNiceGridColumns(grid, TROPHY_CATALOG.length);
  grid.querySelectorAll(".trophy-scroll-btn").forEach(btn => {
    btn.onclick = () => {
      const target = document.getElementById(btn.dataset.target);
      if (target) target.scrollBy({left: parseInt(btn.dataset.dir, 10) * 130, behavior: "smooth"});
    };
  });
}

boot();
