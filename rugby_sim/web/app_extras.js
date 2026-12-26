// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
// ===================== Extras (Animation test + Trophy Cabinet) =====================

function enterExtrasMode() {
  navTo("screen-extras", "Extras", () => { showScreen("screen-extras"); renderActiveEngineNote(); });
  document.getElementById("extras-animation-test").onclick = enterExperimental3dMode;
  document.getElementById("extras-trophy-cabinet").onclick = enterTrophyCabinetMode;
  document.getElementById("extras-spatial-demo").onclick = enterSpatialDemoMode;
}

// ---- Trophy Cabinet ----
// Real competitions Tournament mode can actually replay, one cabinet slot
// each - several Tournament-mode "types" can lift the SAME real trophy
// (e.g. a historical Six Nations replay and a real-fixture Six Nations
// replay are still the same real competition), so `kinds` lists every
// `tournamentRunBody` shape that counts toward this one slot. `logoCode`
// matches `COMPETITION_LOGOS`'s own keys (see `competition_logos.py`) -
// `null` for the real competition with no usable Wikipedia `logo =` field
// (Rugby Europe Championship - same honest "no image" fallback every other
// logo lookup in this project already uses). Season mode is deliberately
// NOT wired into this - out of scope for this pass (agreed with the user).
//
// Autumn Nations Series/International Test Matches are deliberately absent
// here (and from Tournament mode's own picker, `NATIONAL_TOURNAMENT_ENTRIES`
// above) - neither is a real trophy with an official winner, so there is no
// cup to collect. Both stay playable in Season mode only.
const TROPHY_CATALOG = [
  {id: "six_nations", name: "Six Nations"},
  {id: "rugby_championship", name: "Rugby Championship"},
  {id: "nations_championship", name: "Nations Championship"},
  {id: "pacific_nations_cup", name: "Pacific Nations Cup"},
  {id: "rugby_europe_championship", name: "Rugby Europe Championship"},
  {id: "world_cup", name: "Rugby World Cup"},
  {id: "premiership", name: "Premiership Rugby"},
  {id: "top14", name: "Top 14"},
  {id: "urc", name: "United Rugby Championship"},
  {id: "super_rugby", name: "Super Rugby Pacific"},
  {id: "pro_d2", name: "Pro D2"},
  {id: "currie_cup", name: "Currie Cup"},
  {id: "japan_league_one", name: "Japan Rugby League One"},
  {id: "champions_cup", name: "European Champions Cup"},
  {id: "challenge_cup", name: "EPCR Challenge Cup"},
  // Fictional - won by sweeping a Draft Cup series 4-0, not by replaying a
  // real competition (see `app_draft_cup.js`). Its image is hardcoded in
  // `app_navigation.js`'s `TROPHY_IMAGES` instead of coming from the
  // `/api/trophy_images` lookup every other entry here uses.
  {id: "draft_cup", name: "Draft Cup"},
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
