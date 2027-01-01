/** The user's own squad between two matches: how fresh everybody is, who is out, and what each of them has done so far. */

import { $, esc, plural } from "../core/html.js";
import { shortPosition } from "../core/rugby.js";
import { askAbout, profileHtml } from "../components/about.js";
import { byColumns } from "../components/columns.js";
import { tableIn } from "../components/pages.js";
import { condition, fit, rating } from "../components/player_parts.js";

const N = "number right";
export const TIRED = 82;

/** What keeps him from playing, or from playing well. */
export const nowHtml = ({ out, condition: fresh }) => out ? `<span class="down">${out.reason === "suspension" ? "suspended" : "injured"}, ${plural(out.matches, "match", "matches")}</span>`
  : fresh < TIRED ? '<span class="muted">tired</span>' : "";

/** "4 (1)": four times from the start and once from the bench. */
const played = ({ matches, started }) => matches ? `${started}${matches > started ? ` (${matches - started})` : ""}` : "";

/** `squad`: see squad_json.py. A click on a row shows everything about him beside the table. */
const squadTable = (squad, hub) => byColumns([
  ["", "36px", man => shortPosition(man.natural_position), "muted"], ["Player", "minmax(0, 1fr)", man => `<b>${esc(man.name)}</b>`, "team"],
  ["Fit", "34px", man => fit(man.natural_fit), "right"], ["Condition", "88px", man => condition(man.condition), ""], ["Now", "124px", nowHtml, ""],
  ['<abbr title="From the start, and from the bench">Played</abbr>', "46px", played, N], ["Minutes", "50px", man => man.minutes || "", N],
  ["Tries", "38px", man => man.tries || "", N], ["Points", "44px", man => man.points || "", N], ["Rating", "46px", man => rating(man.rating), "right"],
], { rows: squad, data: man => `data-do="show-man" data-player="${man.id}"`, classes: man => man.id === hub.man ? "selected" : "", least: 23, most: 30 });

const facts = man => [[Math.round(man.condition), "Condition"], [played(man) || 0, "Played"], [man.minutes, "Minutes"], [man.points, "Points"], [rating(man.rating) || "–", "Rating"]];

export function drawSquad(root, hub) {
  const { squad } = hub.running.state, out = squad.filter(man => man.out).length;
  if (!squad.some(({ id }) => id === hub.man)) hub.man = squad.reduce((best, man) => man.natural_fit > best.natural_fit ? man : best).id;
  root.innerHTML = `<div class="panel"><header><b>Your squad</b><span class="note">${squad.length} players${out ? `, ${out} out` : ""}</span></header><div class="pages" id="own-squad"></div></div>
    <div class="panel" id="own-man"></div>`;
  tableIn(root, "#own-squad", squadTable(squad, hub));
  showMan(hub);
}

async function showMan(hub) {
  const man = hub.running.state.squad.find(({ id }) => id === hub.man), known = await askAbout(man.id).catch(() => null), panel = $("#own-man");
  if (known && panel && hub.man === man.id) panel.innerHTML = profileHtml(known, facts(man));
}

export const squadActions = hub => ({
  "show-man": ({ player }, row) => {
    hub.man = +player;
    $(".selected", row.parentElement)?.classList.remove("selected");
    row.classList.add("selected");
    showMan(hub);
  },
});
