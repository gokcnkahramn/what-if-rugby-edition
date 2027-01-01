/** What the scouts say about the other side: how they play, what they are good at, and what pays against them. */

import { esc, plural } from "../core/html.js";
import { fitAt, numberOf, sheetNames } from "../core/rugby.js";
import { form, shirt } from "../components/player_parts.js";
import { bestChoice, choiceName, whyItPays, worth } from "../components/tactics.js";
import { ABILITIES } from "../components/tactics_words.js";

const KEY_MEN = 3, SHOWN = 3, CLEARLY = 1.5;  // points of ability

const signed = points => `${points > 0 ? "+" : "–"}${Math.abs(points).toFixed(1)}`;

/** `scouting`: the server's answer, null until it is there. `theirs`: their side of the match. */
export function reportHtml(scouting, theirs) {
  if (!scouting) return '<p class="empty">The scouts are writing their report.</p>';
  const { strengths, they_play: play, tactics, kicker } = scouting, names = sheetNames(theirs.lineup);
  return `<div class="body scouts">
    <p class="they-play"><span class="muted">They play</span>${Object.entries(play).map(([axis, choice]) => `<b>${esc(choiceName(axis, choice))}</b>`).join("")}</p>
    <div class="what-pays">${Object.keys(tactics).map(axis => paysHtml(axis, tactics[axis])).join("")}</div>
    <div class="compared">${betterHtml("They are better at", strengths, -1)}${betterHtml("You are better at", strengths, 1)}</div>
    <div class="key-men">${keyMen(theirs).map(man => `<span title="${esc(man.name)}">${shirt(numberOf(man.position))}<b>${esc(names[man.name])}</b><span class="number">${Math.round(fitAt(man, man.position))}</span>${form(man.form)}</span>`).join("")}</div>
    <p class="notes"><span>Kicks at goal: <b>${esc(names[kicker.name] || kicker.name)}</b>, ${kicker.goal_kicking}</span>${missingHtml(theirs.absent)}</p></div>`;
}

/** The best plan of an axis against them, and why. */
function paysHtml(axis, { pays, ahead }) {
  const best = bestChoice(pays), points = pays[best];
  if (points < CLEARLY) return `<p><i></i><b>${esc(choiceName(axis, "balanced"))}</b><span>nothing speaks clearly for another plan</span></p>`;
  const why = whyItPays(axis, best, ahead);
  return `<p title="${esc(why)}">${worth(points)}<b>${esc(choiceName(axis, best))}</b><span>${esc(why)}</span></p>`;
}

/** `whose`: 1 for what we are better at, -1 for them. */
function betterHtml(title, strengths, whose) {
  const rows = Object.entries(strengths).map(([name, [own, their]]) => [name, whose * (own - their)]).filter(([, by]) => by > 0).sort((one, other) => other[1] - one[1]).slice(0, SHOWN);
  return `<div class="${whose > 0 ? "up" : "down"}"><h3>${title}</h3>${rows.map(([name, by]) => `<p><span>${ABILITIES[name]}</span><b class="number">${signed(by)}</b></p>`).join("") || "<p><span>nothing</span></p>"}</div>`;
}

const keyMen = ({ lineup }) => [...lineup].sort((one, other) => fitAt(other, other.position) - fitAt(one, one.position)).slice(0, KEY_MEN);

const missingHtml = absent => absent.length
  ? `<span class="problem" title="${esc(absent.map(({ name, matches }) => `${name}, ${plural(matches, "match", "matches")}`).join("; "))}">Missing: ${esc(absent.slice(0, 2).map(({ name }) => name).join(", "))}${absent.length > 2 ? ` and ${absent.length - 2} more` : ""}</span>` : "";
