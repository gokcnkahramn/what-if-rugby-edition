// Split out of the original app.js - loaded via <script> tags in index.html, same shared global scope, same execution order.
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
  {id: "pacific_nations_cup", title: "Pacific Nations Cup", logoKey: "pacific_nations_cup", realKey: "pacific_nations_cup"},
  {id: "rugby_europe_championship", title: "Rugby Europe Championship", logoKey: "rugby_europe_championship", realKey: "rugby_europe_championship"},
];
// `autumn_nations_series`/`international_test_matches` are deliberately NOT
// listed here - neither is a real trophy competition (the Autumn Nations
// Series is just a set of standalone bilateral Tests each November with no
// official combined table/champion; "International Test Matches" is this
// project's own catch-all bucket for untagged bilateral Tests, not a named
// competition at all), so presenting either as a pickable "tournament" with
// a winner banner would fabricate a result that doesn't exist in reality.
// Both stay fully playable in Season mode (see `season.py`), which already
// treats them as ordinary fixture blocks with no fake champion attached.

const LEAGUE_TOURNAMENT_ENTRIES = [
  {id: "premiership", title: "Premiership Rugby", logoKey: "premiership", clubLeague: "premiership"},
  {id: "top14", title: "Top 14", logoKey: "top14", clubLeague: "top14"},
  {id: "urc", title: "United Rugby Championship", logoKey: "urc", clubLeague: "urc"},
  {id: "super_rugby", title: "Super Rugby Pacific", logoKey: "super_rugby", clubLeague: "super_rugby"},
  {id: "champions_cup", title: "European Champions Cup", logoKey: "champions_cup", clubLeague: "champions_cup"},
  {id: "challenge_cup", title: "EPCR Challenge Cup", logoKey: "challenge_cup", clubLeague: "challenge_cup"},
  {id: "pro_d2", title: "Pro D2", logoKey: "pro_d2", clubLeague: "pro_d2"},
  {id: "currie_cup", title: "Currie Cup", logoKey: "currie_cup", clubLeague: "currie_cup"},
  {id: "japan_league_one", title: "Japan Rugby League One", logoKey: "japan_league_one", clubLeague: "japan_league_one"},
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

async function renderTournamentEntryScreen(entry) {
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
    // `renderTournamentConfig` is awaited here so its own real-seasons fetch
    // (scoped to `entry.clubLeague`, passed via `opts` below) has already
    // replaced the season dropdown's options with this league's real valid
    // years BEFORE the auto-click below fires - otherwise the auto-click
    // could fire while the dropdown still shows the flat, unscoped
    // `SEASON_YEARS` default (e.g. Pro D2/Currie Cup/Japan Rugby League One
    // all have real coverage starting well after 2022), the exact bug the
    // user reported for club+season pickers elsewhere, just one screen over.
    await renderTournamentConfig("real_club", {clubLeague: entry.clubLeague});
    const leagueSel = document.getElementById("t-club-league");
    if (leagueSel) leagueSel.value = entry.clubLeague;
    // Same fix as `renderSimpleRealCompetitionPicker`'s own auto-click: the
    // hub click already decided the league, so don't also make the user
    // click "Load this league's real fixtures" as a separate, redundant
    // step - load it immediately at the season dropdown's own default.
    const loadBtn = document.getElementById("t-club-load");
    if (loadBtn) loadBtn.click();
    return;
  }
  if (entry.merge) {
    renderMergedCompetitionPicker(entry);
    return;
  }
  await renderSimpleRealCompetitionPicker(entry);
}

// A competition with only a modern real-fixture replay (no historical
// editions tracked) - reuses the existing generic "real" config screen,
// just scoped down to this one entry's card (the hub/entry click already
// made the competition choice, no need to show every other one again).
async function renderSimpleRealCompetitionPicker(entry) {
  // Awaited so the season dropdown already shows ONLY `entry.realKey`'s own
  // real valid years (see `renderTournamentConfig`'s "real" branch) before
  // the auto-click below fires - otherwise the auto-click could fire while
  // the season control still shows the flat, unscoped default.
  await renderTournamentConfig("real", {realKey: entry.realKey});
  scopeRealCardsToKey(entry.realKey);
  // Auto-click the one remaining (already-decided) card, same as the merge
  // picker does once ITS own season/edition choice is made - otherwise this
  // flow stops one click short of it: the hub/entry click already picked
  // the competition, so a lone card sitting there still waiting to be
  // clicked (at whatever season the dropdown already defaults to) reads as
  // "I already chose, why is it asking again?" (the same complaint the
  // merge picker's own auto-click already fixed for World Cup/Six Nations/
  // Rugby Championship - this makes every national tournament's entry flow
  // behave the same way). Changing the season dropdown afterward still
  // needs a re-click of this same card, same as it always has.
  const btn = document.querySelector(`#t-real-cards [data-key="${entry.realKey}"]`);
  if (btn) btn.click();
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
  // Flat `SEASON_YEARS` as the synchronous first paint only - replaced
  // below, once `/api/tournament/real/seasons` answers, with this specific
  // competition's own real valid years (that endpoint already adds "2027"
  // for Six Nations itself - see its own docstring - so there's no need to
  // special-case it here too anymore).
  sel.innerHTML = SEASON_YEARS
    .map(y => `<option value="modern:${y}">${y} (real fixture replay)</option>`).join("");
  api(`/api/tournament/real/seasons?key=${encodeURIComponent(entry.merge.realKey)}`).then(res => {
    if (!res.years || !res.years.length) return;
    sel.querySelectorAll('option[value^="modern:"]').forEach(o => o.remove());
    sel.insertAdjacentHTML("afterbegin", res.years
      .map(y => `<option value="modern:${y}">${y} (real fixture replay)</option>`).join(""));
  });
  const historicalEndpoint = entry.merge.historicalType === "historical_sn" ? "historical_six_nations" : "historical_rugby_championship";
  api(`/api/${historicalEndpoint}/years`).then(res => {
    sel.insertAdjacentHTML("beforeend", res.years.map(y => `<option value="hist:${y}">${y} (historical)</option>`).join(""));
  });
  document.getElementById("t-merge-load").onclick = async () => {
    const [kind, year] = document.getElementById("t-merge-year").value.split(":");
    if (kind === "modern") {
      // Awaited so the season dropdown is already scoped to
      // `entry.merge.realKey`'s own real years before `.value = year` is
      // set and the card auto-clicked below - `year` itself already came
      // from this same real-seasons-filtered dropdown above, so this is
      // just keeping the two screens' option lists consistent, not a second
      // validity check.
      await renderTournamentConfig("real", {realKey: entry.merge.realKey});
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

// Bumped on every `renderTournamentConfig` call - lets an in-flight
// per-competition real-seasons fetch (see the "real" branch below) detect
// that a NEWER call has since re-rendered `#t-real-season` and skip
// overwriting it with its own, now-stale result. The same out-of-order-
// response race already found and fixed for the club-league season
// dropdown below (fast back-to-back competition navigation, not just a
// league-select onchange, can trigger it the same way).
let _tournamentConfigRenderToken = 0;

async function renderTournamentConfig(ttype, opts) {
  opts = opts || {};
  const myToken = ++_tournamentConfigRenderToken;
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
    // `opts.realKey` is already known at EVERY current call site (the hub/
    // entry click, or the merge picker's own edition choice - see
    // `renderSimpleRealCompetitionPicker`/`renderMergedCompetitionPicker`),
    // so replace the just-rendered flat `SEASON_YEARS` default with this
    // specific competition's own real valid years (`/api/tournament/real/
    // seasons`, which already knows to add "2027" for Six Nations - see
    // that endpoint's own docstring) before anything else proceeds. The
    // flat list above stays as the synchronous first paint/fallback only -
    // same "render now, replace once the real data answers" pattern the
    // merge picker's own historical-years fetch already uses.
    if (opts.realKey) {
      try {
        const res = await api(`/api/tournament/real/seasons?key=${encodeURIComponent(opts.realKey)}`);
        if (myToken !== _tournamentConfigRenderToken) return; // superseded by a newer render
        const seasonSel = document.getElementById("t-real-season");
        if (seasonSel && res.years && res.years.length) {
          const preferred = seasonSel.value;
          seasonSel.innerHTML = res.years
            .map(y => `<option value="${y}" ${y === preferred ? "selected" : ""}>${y}</option>`).join("");
        }
      } catch (e) { /* real-seasons lookup failing leaves the flat fallback list in place */ }
    } else {
      // No specific competition known yet (shouldn't happen via the current
      // UI, defensive only) - keep the old flat-list-plus-2027 behavior so
      // this branch still renders something sensible.
      document.getElementById("t-real-season")
        .insertAdjacentHTML("afterbegin", `<option value="2027">2027</option>`);
    }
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
    const clubLeagueSel = document.getElementById("t-club-league");
    if (opts.clubLeague) clubLeagueSel.value = opts.clubLeague;
    // Unlike the national "real" cards (stripped down to one via
    // `scopeRealCardsToKey`), this league dropdown stays fully live/
    // switchable even when the hub/entry click already decided one league -
    // so the season list has to re-scope on every league change too, not
    // just once at render time (Pro D2/Currie Cup/Japan Rugby League One in
    // particular have real coverage starting well after `SEASON_YEARS`'
    // 2022 floor - see `api_tournament_real_club_seasons`).
    const refreshClubLeagueSeasons = async () => {
      const seasonSel = document.getElementById("t-club-season");
      if (!seasonSel) return;
      // Guard against out-of-order responses: the initial render's own
      // fetch (awaited below) and a fast follow-up league switch can both
      // be in flight at once, and nothing otherwise guarantees they resolve
      // in request order - a slower EARLIER request (e.g. a league whose
      // fixtures aren't locally cached yet) resolving AFTER a later
      // selection's fetch would silently clobber the correct, just-applied
      // result with stale data for a league the dropdown no longer shows.
      // Confirmed live while testing this fix (switching Pro D2 -> Premiership
      // fast enough left Premiership showing Pro D2's own narrower years).
      const requestedLeague = clubLeagueSel.value;
      try {
        const res = await api(`/api/tournament/real_club/seasons?league=${encodeURIComponent(requestedLeague)}`);
        // Two distinct staleness checks: a newer render of this whole screen
        // (e.g. the user backed out and picked a different competition
        // entirely while this fetch was still in flight) vs. just a newer
        // league selection within the SAME still-visible screen.
        if (myToken !== _tournamentConfigRenderToken) return; // superseded by a newer render
        if (clubLeagueSel.value !== requestedLeague) return; // superseded by a newer selection
        if (res.years && res.years.length) {
          const preferred = seasonSel.value;
          seasonSel.innerHTML = res.years
            .map(y => `<option value="${y}" ${y === preferred ? "selected" : ""}>${y}</option>`).join("");
        }
      } catch (e) { /* leaves the flat fallback list in place */ }
    };
    clubLeagueSel.onchange = refreshClubLeagueSeasons;
    await refreshClubLeagueSeasons();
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
          <span class="ap-club-season-holder"></span>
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
      const apClubSeasonHolder = row.querySelector(".ap-club-season-holder");
      apUnionSel.onchange = () => { apLogo.innerHTML = logoImgHtml(apUnionSel.value, 64); };
      // Each club can have its own real-data-coverage span (`validSeasonsForClub`,
      // app_core.js), so the season `<select>` is fully rebuilt whenever the
      // chosen CLUB changes, not just when the league changes - same fix as
      // Friendly/Draft mode's own club pickers.
      const refreshApClubSeasons = () => {
        apClubSeasonHolder.innerHTML = clubSeasonSelectHtml("", apClubCodeSel.value, (tournamentOptions && tournamentOptions.club_default_season) || "2025")
          .replace('<select id="">', '<select class="ap-club-season">');
      };
      const refreshApClubsForLeague = () => {
        const league = CLUB_LEAGUES.find(l => l.key === apClubLeagueSel.value);
        const clubs = league ? league.clubs : [];
        apClubCodeSel.innerHTML = clubs.map(c => `<option value="${c.code}">${c.name}</option>`).join("");
        apClubLogo.innerHTML = logoImgHtml(apClubCodeSel.value, 64);
        refreshApClubSeasons();
      };
      if (CLUB_LEAGUES.length) {
        apClubLeagueSel.innerHTML = CLUB_LEAGUES.map(l => `<option value="${l.key}">${l.name}</option>`).join("");
        refreshApClubsForLeague();
      }
      apClubLeagueSel.onchange = refreshApClubsForLeague;
      apClubCodeSel.onchange = () => { apClubLogo.innerHTML = logoImgHtml(apClubCodeSel.value, 64); refreshApClubSeasons(); };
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
          apClubLogo.innerHTML = logoImgHtml(apClubCodeSel.value, 64);
          refreshApClubSeasons();
          const seasonSel = apClubSeasonHolder.querySelector(".ap-club-season");
          seasonSel.selectedIndex = Math.floor(Math.random() * seasonSel.options.length);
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
        const season = clubCb.checked ? apClubSeasonHolder.querySelector(".ap-club-season").value : row.querySelector(".ap-season").value;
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
    <div class="row" id="tournament-run-controls">
      <label class="muted">Seed (optional): <input type="number" id="t-seed" style="width:90px"></label>
      <button id="t-run-combined">${window.__tournamentPreselectedMyTeam ? "Start tournament" : "Run tournament"}</button>
      <select id="t-my-team" style="display:none"></select>
    </div>
    <div class="row"><span class="muted" id="t-run-hint"></span><span class="muted" id="t-run-status"></span></div>
    ${wideSplitHtml}` : `
    <div class="row" id="tournament-run-controls">
      <label class="muted">Seed (optional): <input type="number" id="t-seed" style="width:90px"></label>
      <button id="t-run">Run tournament</button>
      <label class="muted">Which team is mine?
        <select id="t-my-team">
          <option value="">(none - just simulate)</option>
          ${teamNames.map(n => `<option value="${n}">${n}</option>`).join("")}
        </select>
      </label>
      <button id="t-run-interactive">Play my matches</button>
    </div>
    <div class="row"><span class="muted" id="t-run-hint"></span><span class="muted" id="t-run-status"></span></div>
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
    body.engine = getSelectedEngine();
    setStatus(status, "starting tournament...");
    setSetupSectionsVisible(false);
    // Once a live, user-controlled fixture is actually underway, the
    // seed/"Play my matches"/team-picker controls above are spent - they
    // only add height above the pitch the user is now focused on.
    const controlsRow = document.getElementById("tournament-run-controls");
    if (controlsRow) controlsRow.style.display = "none";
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
// Which tab was last opened in each group, surviving a full re-render of
// the SAME group (same `groupId` reused, e.g. a live match's own
// "Team management" tab rebuilding itself after a drag-and-drop lineup
// change or an "Apply tactics" click) - without this, every full
// `box.innerHTML` rebuild threw the tab group back to its "closed by
// default" starting state, which looked like being bounced back to the
// main match screen mid-edit (user-reported: dragging a substitution
// closed the whole Team management panel and dropped them back on Live
// stats). A brand-new `groupId` this map has never seen still opens
// closed, same as before - this only remembers a group's OWN prior choice.
let activeTabByGroup = {};

function tabGroupHtml(groupId, tabs) {
  const activeId = activeTabByGroup[groupId];
  const buttons = tabs.map(t => `<button class="tab-btn${t.id === activeId ? " active" : ""}" data-tabgroup="${groupId}" data-tab="${t.id}">${t.label}</button>`).join("");
  const bodies = tabs.map(t => `<div class="tab-body${t.id === activeId ? "" : " hidden"}" data-tabgroup="${groupId}" data-tab-body="${t.id}">${t.bodyHtml}</div>`).join("");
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
          activeTabByGroup[groupId] = btn.dataset.tab;
        } else {
          delete activeTabByGroup[groupId];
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
  if (progress && progress.qualification && progress.qualification.length) {
    tabs.push({id: "qualification", label: "EQP/JIFF", bodyHtml: qualificationTable(progress.qualification)});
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
  box.innerHTML = html;
  wireTabGroups(box);
  box.querySelectorAll(".match-link").forEach(btn => {
    btn.onclick = () => showMatchDetailModal(btn.dataset.matchId);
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
  // Phase 2 of the global engine switch: `pause_hook` (api_tournament.py)
  // already started this fixture on whichever engine the header toggle
  // chose when the tournament was launched - `live_match.engine` says
  // which. The spatial branch attaches to that already-running session
  // (`resumeSpatialControlledSession`, NOT `startSpatialControlledSession`
  // - this match was started server-side, not by this screen) instead of
  // the old engine's `renderLiveMatchState`.
  if (state.live_match && state.live_match.engine === "spatial") {
    const continueTournament = (data) => {
      liveArea.innerHTML = `
        <h3>Full time</h3>
        <p>${data.state.home_name} <strong>${data.state.score_home} - ${data.state.score_away}</strong> ${data.state.away_name}</p>
        <p class="muted">Spatial-engine matches don't have a full box-score report yet - only the final
          score counts toward the tournament.</p>
        <div class="row"><button id="t-continue-after-my-match">Continue tournament</button></div>`;
      document.getElementById("t-continue-after-my-match").onclick = async () => {
        setStatus(status, "continuing tournament...");
        try {
          const next = await api(`/api/tournament/${state.session_id}/resume`, {method: "POST"});
          handleTournamentSessionState(next, status, myTeam);
        } catch (e) {
          showError(status, "Error: " + e.message);
        }
      };
    };
    resumeSpatialControlledSession(state.live_match, {
      mountId: "tournament-live-area", idPrefix: "spatial-controlled-tournament", onFinished: continueTournament,
      competitionKey: currentTournamentLogoKey(),
    });
    return;
  }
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
  }, "tournament-live-area", mySide, "tournament-live-area", undefined,
     currentTournamentLogoKey());
}

// Maps the currently-running tournament's own `window.__tournamentRunParams`
// (set by `renderTournamentRunArea`) to the key the live scoreboard's center
// logo should resolve - `.key`/`.league` hold the real lookup key only for
// "real"/"real_club" entries; every other entry type is tagged only by
// `.type`, so it needs its own explicit mapping to a `COMPETITION_LOGOS`
// code (see `competitionCenterLogoSrc` in app_live_match.js). Returns
// undefined for "custom" (no real competition logo exists) - the
// scoreboard itself falls back to the World Rugby logo in that case.
function currentTournamentLogoKey() {
  const p = window.__tournamentRunParams;
  if (!p) return undefined;
  if (p.type === "real") return p.key;
  if (p.type === "real_club") return p.league;
  if (p.type === "world_cup_2027") return "world_cup_2027";
  if (p.type === "historical_world_cup") return "world_cup";
  if (p.type === "historical_six_nations") return "six_nations";
  if (p.type === "historical_rugby_championship") return "rugby_championship";
  return undefined;
}

function standingsTable(rows) {
  // `penalty_points` (Phase 2 JIFF matchday-average sanction, Top 14/Pro
  // D2 only - see `transfers.py`'s own "Phase 2" docstring section) is 0
  // for every other league/row, so the extra column only ever shows a
  // value where a real season-end deduction actually applied.
  const hasPenalty = rows.some(r => r.penalty_points);
  const body = rows.map(r => `
    <tr><td>${r.team}</td><td>${r.played}</td><td>${r.won}</td><td>${r.drawn}</td><td>${r.lost}</td>
    <td>${r.points_for}</td><td>${r.points_against}</td><td>${r.points_diff}</td>
    ${hasPenalty ? `<td>${r.penalty_points ? `<span style="color:#c0392b">-${r.penalty_points}</span>` : ""}</td>` : ""}
    <td>${r.table_points}</td></tr>`).join("");
  return `<table class="stats"><tr><th>Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th>PF</th><th>PA</th><th>+/-</th>${hasPenalty ? "<th>Pen</th>" : ""}<th>Pts</th></tr>${body}</table>`;
}

// Phase 2 (`transfers.py`'s own "Phase 2" docstring section) - real
// matchday-squad EQP/JIFF season-average compliance, one row per club with
// an implemented rule (Premiership/Top 14/Pro D2 only). Shared by the
// in-progress running snapshot (`progress.qualification`) and the finished
// `report.qualification_report` - same shape either way.
function qualificationTable(rows) {
  const body = rows.map(r => {
    const label = r.flag === "ENG" ? "EQP" : "JIFF";
    const statusHtml = r.compliant
      ? `<span style="color:#2e7d32">compliant</span>`
      : (r.penalty_kind === "points_deduction"
        ? `<span style="color:#c0392b">-${r.penalty_points} pts</span>`
        : `<span style="color:#c0392b">below threshold</span>`);
    return `<tr><td>${r.club}</td><td>${label}</td><td>${r.average} / ${r.threshold}</td>
      <td>${r.matches_counted}</td><td>${statusHtml}</td></tr>`;
  }).join("");
  return `<table class="stats"><tr><th>Club</th><th>Rule</th><th>Season avg / threshold</th><th>Matches</th><th>Status</th></tr>${body || `<tr><td colspan="5" class="muted">No matches played yet.</td></tr>`}</table>
    <p class="muted">EQP/JIFF are real eligibility rules this project can only approximate via each player's real nationality (see Season mode's cap panel docs) - Premiership's real sanction is a federation revenue cut this project has no finance system to apply, so it's shown as a compliance flag only; Top 14/Pro D2's real sanction IS a league-table points deduction, applied above once their season is complete.</p>`;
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

// Separate from `playerTournamentStatsTable` above (that one's "Avg
// performance" is a static ability-plus-scoring heuristic) - this is the
// real per-match 1-10 rating average (`average_rating10`), only populated
// for players with at least one rated match (`matches_rated` > 0 - today
// that means at least one Old Engine match; the Spatial Engine has no
// per-player rating system yet, see the plan this implements).
function playerRatingStatsTable(rows) {
  const body = rows.map(s => `
    <tr><td>${logoImgHtml(s.team, 18)}${s.name}</td><td>${s.team}</td><td>${s.position || ""}</td>
    <td>${s.average_rating10 === null || s.average_rating10 === undefined ? "-" : s.average_rating10}</td>
    <td>${s.matches_rated}</td></tr>`).join("");
  return `<table class="stats">
    <tr><th>Player</th><th>Team</th><th>Position</th><th>Avg rating (1-10)</th><th>Rated matches</th></tr>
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

// User-reported: opening a match's full report from the live-progress
// sidebar (`renderTournamentProgress`'s "Results so far"/bracket/injury/
// card tabs) used to render it INLINE below the sidebar's own tabs
// (`showMatchDetail` above, still used by the finished-tournament report
// screen where there's no sidebar-height constraint) - a full box-score
// report is routinely taller than the sidebar's own capped height, so this
// was the other real driver of the sidebar needing its own scrollbar. Opens
// as a plain full-screen modal instead (`.modal-overlay`/`.modal-card`,
// style.css) - doesn't touch the sidebar's layout/height at all, closes on
// the X button or a click on the dark backdrop.
async function showMatchDetailModal(matchId) {
  let overlay = document.getElementById("match-detail-modal");
  if (overlay) overlay.remove();
  overlay = document.createElement("div");
  overlay.id = "match-detail-modal";
  overlay.className = "modal-overlay";
  overlay.innerHTML = `
    <div class="modal-card">
      <div class="modal-close-row"><button id="match-detail-modal-close">Close</button></div>
      <div id="match-detail-modal-body"><span class="muted">loading...</span></div>
    </div>`;
  document.body.appendChild(overlay);
  const close = () => overlay.remove();
  overlay.onclick = (e) => { if (e.target === overlay) close(); };
  document.getElementById("match-detail-modal-close").onclick = close;
  try {
    const data = await api(`/api/match/${matchId}`);
    renderReport(data, "match-detail-modal-body");
  } catch (e) {
    document.getElementById("match-detail-modal-body").innerHTML =
      `<span class="muted">Could not load match detail: ${e.message}</span>`;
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
  // A knockout/bracket format (World Cup, Nations Championship finals
  // weekend) already sends its own real `report.champion`. A pure
  // round-robin format (Six Nations, Rugby Championship, ...) has no such
  // field at all - the real winner there is just whoever tops the final
  // table, same fallback `trophyForMyTeam` already uses below.
  const fallbackWinner = !report.champion && report.standings && report.standings.length
    ? report.standings[0].team : null;
  const winner = report.champion || fallbackWinner;
  if (winner) {
    const label = report.champion ? "Champion" : "Winner";
    html += `<div class="champion-banner">${logoImgHtml(winner, 48)}<span>${label}: <strong>${winner}</strong></span></div>`;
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
  if (report.qualification_report && report.qualification_report.length) {
    finalTabs.push({id: "final-qualification", label: "EQP/JIFF", bodyHtml: qualificationTable(report.qualification_report)});
  }
  if (report.team_stats && report.team_stats.length) {
    finalTabs.push({id: "final-team-stats", label: "Team tournament stats", bodyHtml: teamTournamentStatsTable(report.team_stats)});
  }
  if (report.top_scorers && report.top_scorers.length) {
    finalTabs.push({id: "final-top-scorers", label: "Tournament top scorers", bodyHtml: playerTournamentStatsTable(report.top_scorers, false)});
  }
  if (report.top_performers_rating && report.top_performers_rating.length) {
    const ratingHtml = `<p class="muted">Real per-match 1-10 rating average, separate from "Avg performance" above -
      only counts matches that actually produced a rating (Old Engine matches today; the
      Spatial Engine has no per-player rating system yet, see README).</p>
      ${playerRatingStatsTable(report.top_performers_rating)}`;
    finalTabs.push({id: "final-top-performers-rating", label: "Top performers (match rating)", bodyHtml: ratingHtml});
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

