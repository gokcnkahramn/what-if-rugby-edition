// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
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
let KIT_PATTERNS = {};  // code -> {home:{type,colors},away:{type,colors}} real kit pattern (data/sources/*_kit_patterns.py)
let TEAM_AWAY_COLORS = {}; // code -> real away-kit base hex, only when it genuinely differs from TEAM_COLORS (data/sources/club_away_colors.py)
let COMPETITION_LOGOS = {}; // competition code -> "/logos/comp_<code>.png" (data/sources/competition_logos.py)
let TROPHY_IMAGES = {}; // trophy catalog id -> "/logos/trophy_<id>.png" (data/sources/trophy_images.py) - a REAL trophy photo, not a crest
let PITCH_AD_BOARDS = {}; // competition code (same space as COMPETITION_LOGOS) or "<code>_alt" -> "/logos/.../adboard_<id>.png" (see api_pitch_ad_boards)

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

// Real kit pattern for a team name/code (see `data/sources/club_kit_patterns.py`/
// `team_kit_patterns.py`) - `null` for anything not a real, known team (same
// "nothing honest to look up" convention as `teamColorFor`'s fallback) or a
// known team with no recorded pattern data at all (distinct from a known
// `duz` entry, which IS present but just means "no accent pattern").
function kitPatternFor(codeOrName) {
  const code = (KIT_PATTERNS[codeOrName] && codeOrName) || NAME_TO_CODE[codeOrName];
  return (code && KIT_PATTERNS[code]) || null;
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
// rugby (the away side changes), and most teams now DO have real away-kit
// data (`TEAM_AWAY_COLORS`/`teamAwayColorFor` below) - but plenty still
// don't (whoever hasn't had a real away color hand-supplied yet falls back
// to their own home base, same color as the home side), so this clash nudge
// stays as the honest fallback for exactly those remaining teams: if the
// two resolved colors are too close to tell apart, nudge the AWAY team's
// color toward white or black (whichever is further from its own current
// shade) by a fixed, modest amount - still visibly "that team's color
// family," just distinguishable, and documented here as a display-only
// adjustment, never written back to `TEAM_COLORS`/the real data itself.
const CLASH_DISTANCE_THRESHOLD = 90;
const CLASH_SHIFT_AMOUNT = 0.45;
// Real away-kit base color for a team, when it's genuinely a different
// solid color from the home kit (`TEAM_AWAY_COLORS`) - falls back to the
// SAME base `teamColorFor` already returns for home, which is correct real
// behavior for the vast majority of teams whose away kit is just an accent/
// trim change on the same base rather than a different base entirely.
function teamAwayColorFor(codeOrName) {
  const code = (TEAM_AWAY_COLORS[codeOrName] && codeOrName) || NAME_TO_CODE[codeOrName];
  return (code && TEAM_AWAY_COLORS[code]) || teamColorFor(codeOrName);
}

function resolveTeamColors(homeName, awayName) {
  const home = teamColorFor(homeName);
  let away = teamAwayColorFor(awayName);
  if (home && away && colorDistance(home, away) < CLASH_DISTANCE_THRESHOLD) {
    const rgb = hexToRgb(away);
    const luminance = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255;
    const toward = luminance > 0.5 ? [0, 0, 0] : [255, 255, 255];
    away = rgbToHex(rgb.map((c, i) => c + (toward[i] - c) * CLASH_SHIFT_AMOUNT));
  }
  // The home side always wears its real home kit; the away side wears its
  // real AWAY kit (most teams' away kit is just `duz` - i.e. identical to
  // today's plain base color, so this is a no-op for them) - a genuine
  // real-kit distinction, independent of (and on top of) the clash-nudge
  // above, which only ever adjusts the shown COLOR, never the pattern.
  const homeKit = kitPatternFor(homeName);
  const awayKit = kitPatternFor(awayName);
  return {
    home, away,
    homePattern: homeKit ? homeKit.home : null,
    awayPattern: awayKit ? awayKit.away : null,
  };
}
// The World Rugby Dream Team isn't a real union, so it has no crest of
// its own - it shows the real World Rugby governing-body logo instead
// (fetched via the same `competition_logos.py` pipeline as Six Nations/
// Rugby Championship/World Cup, under the "world_rugby" code). Matched by
// a name PREFIX (not exact equality) since the drafted team's own display
// name is "World Rugby Dream Team <year>", not a fixed constant.
const DREAM_TEAM_DEFAULT_NAME = "World Rugby Dream Team";

// The Hall of Fame Legends team (`_build_legends_vs_dreamteam_teams`,
// Animation test's "Legends v Dream Team" fixture) isn't a real union
// either - it shows the real World Rugby Hall of Fame emblem the user
// supplied, fetched through the same `comp_<code>.png`/`COMPETITION_LOGOS`
// pipeline every other hand-sourced competition logo (Autumn Nations
// Series, Rugby Europe Championship) already uses, under the "hof" code
// (see `HAND_SOURCED_LOGO_CODES` in competition_logos.py) - not a one-off
// loose static file.
const HALL_OF_FAME_TEAM_NAME = "Hall of Fame Legends";

function logoImgHtml(codeOrName, size) {
  size = size || 20;
  if (codeOrName === HALL_OF_FAME_TEAM_NAME) {
    const src = COMPETITION_LOGOS.hof;
    if (src) return `<img src="${src}" alt="" class="logo-img" style="width:${size}px;height:${size}px;object-fit:contain;vertical-align:middle;margin-right:4px">`;
  }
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

// A union's own pool builder (`build_union_pool`, backend) honestly falls
// back to the closest season it actually has real rows for when the
// requested one has none (common for Tier 2 unions, and even some Tier 1
// ones at an older season - confirmed live: South Africa/New Zealand
// `season=2023` both silently come back as real `'26` data) - every
// returned player's `era` (`_player_json`'s `era` field) reflects what was
// ACTUALLY used, never the request, so this was previously invisible in the
// UI (user-reported: "2023'ü seçtim ama oyuncu adları 2026'da" - no era
// mismatch was ever surfaced, so a genuine data-coverage gap read as a
// bug). Every season+pool loader below appends this note to its own status
// line instead of silently pretending the requested season was honored.
function poolSeasonMismatchNote(players, requestedSeason) {
  if (!players || !players.length || !requestedSeason) return "";
  const expectedEra = "'" + String(requestedSeason).slice(-2);
  const eras = [...new Set(players.map(p => p.era).filter(Boolean))];
  if (!eras.length || eras.includes(expectedEra)) return "";
  return ` - no real ${requestedSeason} data for this side; showing its closest real season instead (${eras.join("/")})`;
}

// Which of `SEASON_YEARS` a specific club actually has real data for -
// mirrors `club_registry.py`'s own `clubs_active_in_season` predicate
// (first_season/last_season/excluded_seasons, see `ClubEntry`'s docstring),
// using the per-club bounds `/api/clubs` now also returns (see
// `app_navigation.js`'s `CLUB_LEAGUES` population). A club missing from
// `CLUB_LEAGUES` (shouldn't happen, defensive only) gets the full list
// rather than an empty dropdown. Unions have no equivalent bounded span -
// every currently-fielded union has real coverage for every `SEASON_YEARS`
// year, so union pickers intentionally keep using `seasonSelectHtml` as-is.
function validSeasonsForClub(code) {
  let entry = null;
  for (const league of CLUB_LEAGUES) {
    entry = league.clubs.find(c => c.code === code);
    if (entry) break;
  }
  if (!entry) return SEASON_YEARS;
  return SEASON_YEARS.filter(y => {
    const year = Number(y);
    if (entry.first_season && year < Number(entry.first_season)) return false;
    if (entry.last_season && year > Number(entry.last_season)) return false;
    if ((entry.excluded_seasons || []).includes(y)) return false;
    return true;
  });
}

// Union twin of `validSeasonsForClub`: unlike a club (whose real
// first/last-season bounds are hand-curated in `club_registry.py` and
// already shipped with `/api/clubs`), a union's real per-season data
// coverage is only knowable by actually checking the dataset - so this
// calls the server (`/api/union/<code>/seasons`, cheap/cached after the
// first hit) instead of filtering a locally-known table. Cached per code so
// flipping back and forth between unions in the same session doesn't
// refetch. User-reported: the union+season picker used to offer every
// `SEASON_YEARS` year even for unions whose real data silently falls back
// to a different season server-side (`build_union_pool`'s own
// `_collect_raw_entries` fallback) - this makes that fallback visible
// up-front in the dropdown itself, not just after loading via
// `poolSeasonMismatchNote`.
const _unionSeasonsCache = {};
async function validSeasonsForUnion(code) {
  if (!code) return SEASON_YEARS;
  if (_unionSeasonsCache[code]) return _unionSeasonsCache[code];
  try {
    const res = await api(`/api/union/${code}/seasons`);
    const years = (res.years && res.years.length) ? res.years : SEASON_YEARS;
    _unionSeasonsCache[code] = years;
    return years;
  } catch (e) {
    return SEASON_YEARS;
  }
}

// Rebuilds an existing union `<select>` (season picker)'s options in place
// to only the real years `validSeasonsForUnion` reports for the currently
// chosen union, keeping `preferred` selected if it's still valid or falling
// back to the most recent real year otherwise (same convention
// `clubSeasonSelectHtml` already uses for clubs).
async function refreshUnionSeasonSelect(seasonSel, unionCode) {
  const preferred = seasonSel.value;
  const years = await validSeasonsForUnion(unionCode);
  const selected = years.includes(preferred) ? preferred : years[0];
  seasonSel.innerHTML = years.map(y => `<option value="${y}" ${y === selected ? "selected" : ""}>${y}</option>`).join("");
}

// `seasonSelectHtml` twin that only offers a given club's real valid years
// (see `validSeasonsForClub` above) instead of the full flat `SEASON_YEARS`
// list - used by every club+season picker (never a union+season picker,
// which has no such bound). `preferred`, if still valid for this club, wins;
// otherwise falls back to this club's own most recent valid year so the
// control never silently keeps an out-of-range year selected.
function clubSeasonSelectHtml(id, code, preferred) {
  const years = validSeasonsForClub(code);
  const selected = years.includes(preferred) ? preferred : years[0];
  return `<select id="${id}">` +
    years.map(y => `<option value="${y}" ${y === selected ? "selected" : ""}>${y}</option>`).join("") +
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
      const seasonSel = document.getElementById(`${this.side}-season`);
      const updateLogo = () => { logoSpan.innerHTML = logoImgHtml(sel.value, 28); };
      sel.onchange = () => { updateLogo(); refreshUnionSeasonSelect(seasonSel, sel.value); };
      updateLogo();
      refreshUnionSeasonSelect(seasonSel, sel.value);
      document.getElementById(`${this.side}-random`).onclick = async () => {
        sel.selectedIndex = Math.floor(Math.random() * sel.options.length);
        updateLogo();
        await refreshUnionSeasonSelect(seasonSel, sel.value);
        seasonSel.selectedIndex = Math.floor(Math.random() * seasonSel.options.length);
      };
      document.getElementById(`${this.side}-load`).onclick = async () => {
        const code = sel.value, season = document.getElementById(`${this.side}-season`).value || "2026";
        const status = document.getElementById(`${this.side}-load-status`);
        setStatus(status, "loading (first time may hit the network)...");
        const players = await api(`/api/pool/${code}?season=${encodeURIComponent(season)}`);
        this.pool = players;
        this.name = this.name || sel.options[sel.selectedIndex].text.split(" - ")[1];
        document.getElementById(`${this.side}-name`).value = this.name;
        setStatus(status, `${players.length} players loaded.${poolSeasonMismatchNote(players, season)}`);
      };
    } else if (this.mode === "club") {
      area.innerHTML = `
        <div class="row">
          <span id="${this.side}-club-logo">${logoImgHtml(null, 28)}</span>
          <select id="${this.side}-club-league"></select>
          <select id="${this.side}-club"></select>
          <span id="${this.side}-club-season-holder"></span>
          <button id="${this.side}-club-random">Random</button>
          <button id="${this.side}-club-load">Load pool</button>
          <span class="muted" id="${this.side}-load-status"></span>
        </div>
        <p class="muted">Domestic club rugby (Premiership/Top 14/URC/Super Rugby Pacific) -
        real rugbydata-derived ratings, same pipeline as national pools.</p>`;
      const leagueSel = document.getElementById(`${this.side}-club-league`);
      const clubSel = document.getElementById(`${this.side}-club`);
      const clubLogoSpan = document.getElementById(`${this.side}-club-logo`);
      const seasonHolder = document.getElementById(`${this.side}-club-season-holder`);
      leagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
      const updateClubLogo = () => { clubLogoSpan.innerHTML = logoImgHtml(clubSel.value, 28); };
      // Each club can have its own real-data-coverage span (see
      // `validSeasonsForClub`), so the season `<select>` is fully rebuilt
      // whenever the chosen CLUB changes, not just when the league changes.
      const refreshSeasons = () => {
        seasonHolder.innerHTML = clubSeasonSelectHtml(`${this.side}-club-season`, clubSel.value);
      };
      const refreshClubs = () => {
        const league = CLUB_LEAGUES.find(l => l.key === leagueSel.value) || CLUB_LEAGUES[0];
        clubSel.innerHTML = (league ? league.clubs : []).map(c => `<option value="${c.code}">${c.name}</option>`).join("");
        updateClubLogo();
        refreshSeasons();
      };
      leagueSel.onchange = refreshClubs;
      clubSel.onchange = () => { updateClubLogo(); refreshSeasons(); };
      refreshClubs();
      document.getElementById(`${this.side}-club-random`).onclick = () => {
        leagueSel.selectedIndex = Math.floor(Math.random() * leagueSel.options.length);
        refreshClubs();
        clubSel.selectedIndex = Math.floor(Math.random() * clubSel.options.length);
        updateClubLogo();
        refreshSeasons();
        const seasonSel = document.getElementById(`${this.side}-club-season`);
        seasonSel.selectedIndex = Math.floor(Math.random() * seasonSel.options.length);
      };
      document.getElementById(`${this.side}-club-load`).onclick = async () => {
        const code = clubSel.value, season = document.getElementById(`${this.side}-club-season`).value || "2026";
        const status = document.getElementById(`${this.side}-load-status`);
        setStatus(status, "loading (first time may hit the network)...");
        const players = await api(`/api/club_pool/${code}?season=${encodeURIComponent(season)}`);
        this.pool = players;
        this.name = this.name || clubSel.options[clubSel.selectedIndex].text;
        document.getElementById(`${this.side}-name`).value = this.name;
        setStatus(status, `${players.length} players loaded.${poolSeasonMismatchNote(players, season)}`);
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
          setStatus(status, `${this.pool.length} players in the mix.${poolSeasonMismatchNote(players, season)}`);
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
      <div class="row bench-pick-list" id="${this.side}-bench-list">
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
    // "nation" | "club" - which picker is active. Mirrors `TeamBuilder`'s own
    // "By nation"/"By club" mode split and Draft mode's separate union/club
    // pickers, so an AI-controlled side can draft from a real domestic club
    // pool too, not just a national union - previously the only option here.
    this.poolMode = "nation";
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
      <div class="row ad-pool-mode-row">
        <button type="button" class="ad-mode-nation ${this.poolMode === "nation" ? "active" : ""}">By nation</button>
        <button type="button" class="ad-mode-club ${this.poolMode === "club" ? "active" : ""}">By club</button>
      </div>
      <div class="row ad-union-row">
        <span class="ad-union-logo">${logoImgHtml(null, 28)}</span>
        <select class="ad-union">${UNIONS.map(u => `<option value="${u.code}">${u.code} - ${u.name}</option>`).join("")}</select>
        ${seasonSelectHtml("", "2026").replace('<select id="">', '<select class="ad-season">')}
      </div>
      <div class="row ad-club-row">
        <span class="ad-club-logo">${logoImgHtml(null, 28)}</span>
        <select class="ad-club-league"></select>
        <select class="ad-club"></select>
        <span class="ad-club-season-holder"></span>
      </div>
      <div class="row">
        <button class="ad-go">Auto-draft XV</button>
        <span class="muted ad-status"></span>
      </div>`;
    const legendsCb = this.el.querySelector(".ad-legends");
    const poolModeRow = this.el.querySelector(".ad-pool-mode-row");
    const unionRow = this.el.querySelector(".ad-union-row");
    const clubRow = this.el.querySelector(".ad-club-row");
    const unionSel = this.el.querySelector(".ad-union");
    const seasonSel = this.el.querySelector(".ad-season");
    const unionLogoSpan = this.el.querySelector(".ad-union-logo");
    const clubLogoSpan = this.el.querySelector(".ad-club-logo");
    const clubLeagueSel = this.el.querySelector(".ad-club-league");
    const clubSel = this.el.querySelector(".ad-club");
    const clubSeasonHolder = this.el.querySelector(".ad-club-season-holder");
    const status = this.el.querySelector(".ad-status");

    // Each club can have its own real-data-coverage span (`validSeasonsForClub`),
    // so the season `<select>` is fully rebuilt whenever the chosen CLUB
    // changes, not just when the league changes - same fix as `TeamBuilder`'s
    // own "by club" mode.
    const refreshClubSeasons = () => {
      clubSeasonHolder.innerHTML = clubSeasonSelectHtml("", clubSel.value).replace('<select id="">', '<select class="ad-club-season">');
    };
    const refreshClubs = () => {
      const league = CLUB_LEAGUES.find(l => l.key === clubLeagueSel.value) || CLUB_LEAGUES[0];
      clubSel.innerHTML = (league ? league.clubs : []).map(c => `<option value="${c.code}">${c.name}</option>`).join("");
      clubLogoSpan.innerHTML = logoImgHtml(clubSel.value, 28);
      refreshClubSeasons();
    };
    clubLeagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
    refreshClubs();
    clubLeagueSel.onchange = refreshClubs;
    clubSel.onchange = () => { clubLogoSpan.innerHTML = logoImgHtml(clubSel.value, 28); refreshClubSeasons(); };

    // User-reported: "By club" already showed a crest here but "By nation"
    // didn't (`TeamBuilder`'s own nation picker always has, this AI-side
    // panel just never got it) - same `logoImgHtml`/`refreshUnionSeasonSelect`
    // pair `TeamBuilder`'s nation mode now uses.
    const updateUnionLogo = () => { unionLogoSpan.innerHTML = logoImgHtml(unionSel.value, 28); };
    updateUnionLogo();
    refreshUnionSeasonSelect(seasonSel, unionSel.value);
    unionSel.onchange = () => { updateUnionLogo(); refreshUnionSeasonSelect(seasonSel, unionSel.value); };

    const syncPoolModeUi = () => {
      unionRow.style.display = this.poolMode === "nation" ? "" : "none";
      clubRow.style.display = this.poolMode === "club" ? "" : "none";
      this.el.querySelector(".ad-mode-nation").classList.toggle("active", this.poolMode === "nation");
      this.el.querySelector(".ad-mode-club").classList.toggle("active", this.poolMode === "club");
    };
    this.el.querySelector(".ad-mode-nation").onclick = () => { this.poolMode = "nation"; syncPoolModeUi(); };
    this.el.querySelector(".ad-mode-club").onclick = () => { this.poolMode = "club"; syncPoolModeUi(); };
    syncPoolModeUi();

    legendsCb.onchange = () => {
      poolModeRow.style.display = legendsCb.checked ? "none" : "";
      if (legendsCb.checked) { unionRow.style.display = "none"; clubRow.style.display = "none"; }
      else syncPoolModeUi();
    };
    this.el.querySelector(".ad-go").onclick = async () => {
      setStatus(status, "auto-drafting...");
      try {
        let res;
        let requestedSeason = null;
        if (legendsCb.checked) {
          const players = await api("/api/legends");
          res = await api("/api/team/auto_from_ids", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name: `${this.title} (Legends)`, player_ids: players.map(p => p.id), code: "LEG"}),
          });
        } else if (this.poolMode === "club") {
          requestedSeason = clubSeasonHolder.querySelector(".ad-club-season").value;
          res = await api("/api/team/auto", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name: clubSel.options[clubSel.selectedIndex].text, code: clubSel.value, season: requestedSeason}),
          });
        } else {
          requestedSeason = seasonSel.value;
          res = await api("/api/team/auto", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name: unionSel.options[unionSel.selectedIndex].text.split(" - ")[1], code: unionSel.value, season: requestedSeason}),
          });
        }
        this.teamId = res.team_id;
        this.name = res.name;
        // `res.pool` (every drafted player's full JSON, including `era`) lets
        // us tell whether the backend's honest season-fallback kicked in -
        // see `poolSeasonMismatchNote`'s own comment.
        const mismatchNote = requestedSeason ? poolSeasonMismatchNote(res.pool, requestedSeason) : "";
        setStatus(status, (res.problems.length ? `Auto-drafted with issues: ${res.problems.join("; ")}` : "Auto-drafted - ready to play.") + mismatchNote);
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

