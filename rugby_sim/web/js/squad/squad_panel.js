/** Beside the pitch while a squad is picked: what it is worth, its bench and its reserves. */

import { fileButton } from "../core/files.js";
import { esc } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { BENCH_SIZE, shortPosition } from "../core/rugby.js";
import { smallTabs } from "../components/choice.js";
import { shirt } from "../components/player_parts.js";
import { lineBars, whole } from "./squad_parts.js";

const COVER = [["Hooker", "hooker"], ["Loosehead Prop", "loosehead prop"], ["Tighthead Prop", "tighthead prop"], ["Scrum-half", "scrum-half"]];
const BIG = [["Starting XV", undefined], ["Forwards", [1, 2, 3, 4, 5, 6, 7, 8]], ["Backs", [9, 10, 11, 12, 13, 14, 15]]];

/** `place`: the one that is open, see squad.js. `isFixed`: his name and his players can't be exchanged. */
export function squadPanelHtml(squad, place, isFixed) {
  const name = isFixed ? `<b>${esc(squad.name)}</b>` : `<input id="team-name" data-input="team-name" value="${esc(squad.name)}" maxlength="40" aria-label="The team's name">`;
  const somebody = squad.everybody.length ? "" : "disabled";
  return `<header>${crest(squad.code || squad.name, 20)}${name}<span class="note">${15 - squad.missing.length} of 15</span></header>
    <div class="big-numbers">${BIG.map(([label, numbers]) => `<div><b>${whole(squad.strength(numbers))}</b><span>${label}</span></div>`).join("")}</div>
    ${lineBars(squad)}${place >= BENCH_SIZE ? reservesHtml(squad, place) : benchHtml(squad, place)}
    <div class="advice">${advice(squad, place)}</div>
    <footer><button class="button" data-do="fill" ${squad.isFull ? "disabled" : ""}>Fill the rest</button><button class="button" data-do="clear" ${somebody}>Clear</button>
      <span></span><button class="button" data-do="save-team" ${somebody}>Save</button>${isFixed ? "" : fileButton("load-team", "Load")}</footer>`;
}

/** Without reserves there is nothing to choose between. */
const tabsHtml = (squad, open) => squad.travelling
  ? smallTabs("place-list", [["bench", `Bench ${squad.bench.length} of ${BENCH_SIZE}`], ["reserves", `Reserves ${squad.reserves.length} of ${squad.travelling}`]], open)
  : `<b>Bench</b><span class="note">${squad.bench.length} of ${BENCH_SIZE}</span>`;

const benchHtml = (squad, place) => `<header>${tabsHtml(squad, "bench")}</header>
  <div class="players bench">${Array.from({ length: BENCH_SIZE }, (_, seat) => seatHtml(squad.bench[seat], seat, place, shirt(16 + seat), true)).join("")}</div>`;

const reservesHtml = (squad, place) => `<header>${tabsHtml(squad, "reserves")}</header>
  <div class="players bench reserves">${Array.from({ length: squad.travelling }, (_, i) => seatHtml(squad.reserves[i], BENCH_SIZE + i, place, "", false)).join("")}</div>`;

function seatHtml(man, seat, place, before, withFit) {
  const free = '<span class="muted">Empty</span><span></span>', fit = withFit ? `<span class="number right">${man ? Math.round(man.natural_fit) : ""}</span>` : "";
  return `<div class="player ${seat === place ? "selected" : ""}" data-do="place" data-seat="${seat}" title="${esc(man?.name)}">${before}${man
    ? `<span class="name">${esc(man.name)}</span><span class="position">${shortPosition(man.natural_position)}</span>` : free}${fit}</div>`;
}

/** What a match day bench needs, and what becomes of the others. */
function advice({ bench, travelling }, place) {
  if (place >= BENCH_SIZE) return `The ${travelling} reserves go along: for whoever is tired, hurt or suspended.`;
  const nobody = COVER.find(([position]) => !bench.some(({ positions }) => positions.includes(position)));
  return bench.length && nobody ? `Nobody on the bench plays ${nobody[1]}.` : "";
}
