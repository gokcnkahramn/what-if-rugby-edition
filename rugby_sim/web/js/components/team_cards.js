/** Teams to choose from, each with its crest and its shirt. */

import { esc } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { shirtOf } from "./kit.js";

const WIDER_THAN_HIGH = 1.33;

/** How many next to each other: about as many as fill the room, with few holes in the last row. */
export function across(count) {
  const ideal = Math.sqrt(count * WIDER_THAN_HIGH), holes = columns => columns * Math.ceil(count / columns) - count;
  return [-1, 0, 1].map(by => Math.max(1, Math.round(ideal) + by))
    .sort((one, other) => holes(one) - holes(other) || Math.abs(one - ideal) - Math.abs(other - ideal))[0];
}

/**
 * A click calls the screen's `does[name]` with data.team. `teams`: names, or codes with their
 * names: [[code, name], ...]. `columns`: next to each other, if it isn't for this to decide.
 */
export function teamCards(name, teams, chosen, columns = across(teams.length)) {
  const card = ([key, label]) => `<button class="team-card" data-do="${name}" data-team="${esc(key)}" aria-pressed="${key === chosen}">
    <span class="pictures">${crest(key, 48)}${shirtOf(key)}</span><b>${esc(label)}</b></button>`;
  return `<div class="team-cards" style="--across:${columns}">${teams.map(team => card(Array.isArray(team) ? team : [team, team])).join("")}</div>`;
}
