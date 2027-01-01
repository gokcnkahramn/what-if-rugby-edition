/** Everything about a player: what he can do, where he can play, and how he is doing. */

import { getOnce } from "../core/api.js";
import { esc, plural } from "../core/html.js";
import { crest } from "../core/pictures.js";
import { CAN_PLAY_THERE, POSITIONS, eraOf, shortPosition } from "../core/rugby.js";
import { openWindow, windowHead, working } from "../core/window.js";
import { teamOnPitch } from "./pitch.js";
import { gradeOfAbility, gradeOfFit } from "./player_parts.js";

/** Two columns of parts of the game: [[part, [[what the server calls it, label], ...]], ...]. */
const ABILITIES = [
  [
    ["Physical", [["pace", "Pace"], ["acceleration", "Acceleration"], ["strength", "Strength"], ["fitness", "Fitness"], ["agility", "Agility"]]],
    ["Contact", [["tackling", "Tackling"], ["tackle_technique", "Tackle technique"], ["aerial", "High ball"]]],
    ["Set piece", [["scrummaging", "Scrummaging"], ["lineout_jumping", "Line-out jumping"], ["lineout_throwing", "Line-out throwing"]]],
  ], [
    ["Skill", [["handling", "Handling"], ["passing", "Passing"], ["offload", "Offloads"], ["footwork", "Footwork"], ["kicking_game", "Kicks from hand"],
      ["goal_kicking", "Kicks at goal"], ["place_kicking_range", "Range at goal"]]],
    ["Mental", [["game_intelligence", "Reads the game"], ["positioning", "Positioning"], ["leadership", "Leadership"], ["discipline", "Discipline"],
      ["composure", "Composure"], ["versatility", "Versatility"]]],
  ],
];

/** At the end of a player's row. The shell knows what it does, a screen may say more about him. */
export const aboutButton = ({ id, name }) =>
  `<button class="info-button" data-do="about" data-player="${id}" title="All about ${esc(name)}" aria-label="All about ${esc(name)}">i</button>`;

export const askAbout = id => getOnce(`/api/player/${id}`);

/** "Scrum-half, also fly-half", "France, Toulouse", "61 caps". */
function wordsAbout({ natural_position: best, positions, nation, club, caps, ...player }) {
  const others = positions.filter(position => position !== best).slice(0, 2).join(" and "), from = [...new Set([nation, club, eraOf(player)].filter(Boolean))].join(", ");
  return [others ? `${best}, also ${others.toLowerCase()}` : best, from, caps ? plural(caps, "cap") : ""].filter(Boolean);
}

const abilitiesHtml = abilities => `<div class="abilities">${ABILITIES.map(column => `<div>${column.map(([part, all]) => `<h3>${part}</h3>${all.map(([key, label]) =>
  `<p><span>${label}</span><i style="--value:${abilities[key]}%;--grade:var(--grade-${gradeOfAbility(abilities[key])})"></i><b class="number">${abilities[key]}</b></p>`).join("")}`).join("")}</div>`).join("")}</div>`;

/** `facts`: [[value as HTML, label], ...] about how he is doing now. */
const factsHtml = facts => facts.length ? `<div class="big-numbers" style="--facts:${facts.length}">${facts.map(([value, label]) => `<div><b>${value}</b><span>${label}</span></div>`).join("")}</div>` : "";

/** How good he is in every shirt, as a row of small numbers. */
const fitsHtml = fits => `<div class="where">${fits.map((fit, i) =>
  `<span title="${POSITIONS[i]}" class="${fit < CAN_PLAY_THERE ? "off" : ""}">${shortPosition(POSITIONS[i])}<b class="number" style="color:var(--grade-${gradeOfFit(fit)})">${Math.round(fit)}</b></span>`).join("")}</div>`;

const fitsOnPitch = fits => teamOnPitch("home", (_, number) => ({ value: fits[number - 1], classes: fits[number - 1] < CAN_PLAY_THERE ? "faint" : "", data: 'tabindex="-1"' }));

/** Everything he can do, for a panel or a window with more in it. */
export const canDoHtml = player => `${fitsHtml(player.fits)}${abilitiesHtml(player.abilities)}`;

/** For a panel beside a table. */
export const profileHtml = (player, facts = []) => `<div class="profile">
  <div class="who-he-is">${crest(player.nation, 40)}<p><b>${esc(player.name)}</b><span>${wordsAbout(player).map(esc).join(". ")}</span></p></div>
  ${factsHtml(facts)}${canDoHtml(player)}</div>`;

/** On top of the screen that is open. */
export async function openProfile(id, facts = []) {
  const player = await working("Looking him up", () => askAbout(id));
  if (!player) return;
  openWindow(`${windowHead(player.name, wordsAbout(player).map(esc).join(". "), true, crest(player.nation, 34))}
    <div class="profile beside-a-pitch"><div>${factsHtml(facts)}${abilitiesHtml(player.abilities)}</div>${fitsOnPitch(player.fits)}</div>`, { size: "wide" });
}
