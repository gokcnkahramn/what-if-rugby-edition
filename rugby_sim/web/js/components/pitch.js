/** Two drawings of a pitch: a whole one seen from the side, and a team standing on half of one. */

import { esc } from "../core/html.js";
import { boardSource } from "../core/pictures.js";
import { POSITIONS } from "../core/rugby.js";
import { gradeOfCondition, shirt } from "./player_parts.js";

const CHALK = "243, 240, 227";

/** 100 m and two in-goals of 10 m, 70 m wide. */
function grass(posts) {
  const across = (x, dash = "", light = .5) => `<path d="M${x} 0V70" stroke="rgba(${CHALK}, ${light})" stroke-dasharray="${dash}"/>`;
  const along = y => `<path d="M10 ${y}H110" stroke="rgba(${CHALK}, .28)" stroke-dasharray="3 7"/>`;
  const goal = x => `<path d="M${x} 32.2v5.6" stroke="rgb(${CHALK})" stroke-width=".9"/><circle cx="${x}" cy="32.2" r=".8" fill="rgb(${CHALK})"/><circle cx="${x}" cy="37.8" r=".8" fill="rgb(${CHALK})"/>`;
  const mown = [10, 30, 50, 70, 90, 110].map(x => `<rect x="${x}" width="10" height="70" fill="var(--grass-2)"/>`).join("");
  return `${mown}<rect width="10" height="70" fill="rgba(0, 0, 0, .2)"/><rect x="110" width="10" height="70" fill="rgba(0, 0, 0, .2)"/>
    <g fill="none" stroke-width=".3">${[10, 32, 60, 88, 110].map(x => across(x)).join("")}${across(50, "2 2", .35)}${across(70, "2 2", .35)}
      ${across(15, "1.5 6", .3)}${across(105, "1.5 6", .3)}${[5, 15, 55, 65].map(along).join("")}</g>${posts ? goal(10) + goal(110) : ""}`;
}

/** Room above and below the touchlines for the advertising boards, in metres. */
const MARGIN = 2.5;

export const wholePitch = () =>
  `<svg class="lines" viewBox="0 ${-MARGIN} 120 ${70 + 2 * MARGIN}" preserveAspectRatio="none">${grass(true)}</svg>`;

/** A place on the whole pitch, in metres, as a style. */
export const at = (x, y) => `--x:${(x / 1.2).toFixed(2)}%;left:var(--x);top:${((y + MARGIN) / (70 + 2 * MARGIN) * 100).toFixed(2)}%`;

export function boardStyle(competition) {
  const source = boardSource(competition);
  return source ? `--board:url('${source}')` : "";
}

// Front row first, full-back last. No two of them touch, whatever they are called.
const PLACES = [
  [24, 8.5], [50, 8.5], [76, 8.5], [36, 22], [64, 22], [17, 34], [83, 34], [50, 35],
  [37, 47], [62, 56], [13, 78], [36, 68], [66, 71], [87, 80], [50, 90],
];

/**
 * A team, position by position. `man(position, number)` returns {name, value, condition,
 * below, classes, data, wears} or nothing for a shirt nobody wears; `data` are the attributes
 * of its button. `side`: whose colours, unless somebody `wears` a shirt of his own.
 */
export function teamOnPitch(side, man, extra = "") {
  const markers = POSITIONS.map((position, i) => {
    const { name = "", value, condition, below = "", classes = "", data = "", wears } = man(position, i + 1) || {};
    const strip = value == null ? below : `<span class="sub number">${Math.round(value)}${condition == null ? "" :
      `<i style="--value:${condition}%;--grade:var(--grade-${gradeOfCondition(condition)})"></i>`}</span>${below}`;
    return `<button class="marker ${classes}" ${data} style="left:${PLACES[i][0]}%;top:${PLACES[i][1]}%">
      ${wears || shirt(i + 1)}${name ? `<span class="who">${esc(name)}</span>` : ""}${strip}</button>`;
  });
  return `<div class="pitch ${side} ${extra}"><svg class="lines" viewBox="0 0 70 78" preserveAspectRatio="xMidYMid slice">
    <g transform="rotate(90) translate(-6 -70)">${grass(false)}</g></svg>${markers.join("")}</div>`;
}
