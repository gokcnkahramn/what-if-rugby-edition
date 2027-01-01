/** What a manager can ask of his team, before a match and during it, and what that is worth against this opponent. */

import { esc, optionsHtml } from "../core/html.js";
import { segments } from "./choice.js";
import { ABILITIES, AXES } from "./tactics_words.js";

const WORTH_A_WORD = 1;  // points of ability

const optionOf = (axis, choice) => AXES.find(([one]) => one === axis)[2].find(([value]) => value === choice) || [];
export const choiceName = (axis, choice) => optionOf(axis, choice)[1] || "";

/** An arrow: it pays, it costs, or nothing to speak of. */
export const worth = points => Math.abs(points) < WORTH_A_WORD ? "" : `<i class="${points > 0 ? "up" : "down"}">${points > 0 ? "▲" : "▼"}</i>`;

const inPoints = points => points == null ? "" : `${points > 0 ? "+" : points < 0 ? "–" : ""}${Math.abs(points).toFixed(1)} points of ability against them`;

/** `pays`: {choice: points}, "" is what the players do by themselves. */
export const bestChoice = pays => Object.keys(pays).filter(Boolean).reduce((best, one) => pays[one] > pays[best] ? one : best);

/** Why the plan at one end of an axis pays. `ahead`: [[ability, by how much we are better], ...], the two that speak for the first end first. */
export function whyItPays(axis, choice, ahead) {
  const isFirst = AXES.find(([one]) => one === axis)[2][1][0] === choice, [speak, against] = isFirst ? [ahead.slice(0, 2), ahead.slice(2)] : [ahead.slice(2), ahead.slice(0, 2)];
  const [most, by] = speak.reduce((best, one) => one[1] > best[1] ? one : best), [least, behind] = against.reduce((worst, one) => one[1] < worst[1] ? one : worst);
  if (by <= 0) return `they are further ahead in ${ABILITIES[least]} than in ${ABILITIES[most]}`;
  return behind < 0 ? `you are better at ${ABILITIES[most]}, they at ${ABILITIES[least]}` : `${ABILITIES[most]} is where you are furthest ahead`;
}

/** What the choice means. Without one: how the line-up plays by itself, as far as the server knows. */
function choiceHtml([axis, label, options], chosen, byItself, { pays = {} } = {}) {
  const means = optionOf(axis, chosen)[2];
  return `<div class="choice"><span><b>${label}</b><small>${chosen || !byItself ? means : `${means}: ${choiceName(axis, byItself).toLowerCase()}`}</small></span>
    ${segments(`choose-${axis}`, options.map(([value, name, meaning]) => [value, name, "", worth(pays[value] ?? 0), [meaning, inPoints(pays[value])].filter(Boolean).join(". ")]), chosen)}</div>`;
}

/** The best with the ball first, as soon as the server has said who that is. */
function favourites(lineup, worthOf) {
  if (!worthOf) return lineup.map(({ name }) => [name, name]);
  return [...lineup].sort((one, other) => (worthOf[other.name] ?? 0) - (worthOf[one.name] ?? 0)).map(({ name }) => {
    const points = worthOf[name] ?? 0;
    return [name, Math.abs(points) < .1 ? name : `${name}  ${points > 0 ? "▲ +" : "▼ –"}${Math.abs(points).toFixed(1)}`];
  });
}

/**
 * Of one side of a match: its choices so far, its starting fifteen, and what it does without a
 * choice. `scouting`: what the server says about the opponent, null as long as it hasn't.
 */
export const tacticsHtml = ({ tactics: chosen, lineup, by_itself: byItself }, scouting) => `
  <div class="body">${AXES.map(one => choiceHtml(one, chosen[one[0]] || "", byItself[one[0]], scouting?.tactics[one[0]])).join("")}
    <label class="one-line"><b>Get the ball to</b>
      <select class="pick" data-change="choose-favored_player">
        ${optionsHtml([["", "Nobody in particular"], ...favourites(lineup, scouting?.favourites)], chosen.favored_player || "")}</select></label></div>`;

/** The actions of a screen that shows the tactics. `choose(axis, value)`. */
export const tacticsActions = choose => ({
  ...Object.fromEntries(AXES.map(([axis]) => [`choose-${axis}`, ({ value }) => choose(axis, value)])),
  "choose-favored_player": value => choose("favored_player", value),
});

/** Which of them are set, in words: "Blitz, Box kick". */
export const tacticsInWords = chosen => AXES.map(([axis]) => chosen[axis] && choiceName(axis, chosen[axis])).filter(Boolean).map(esc).join(", ") || "Left to the players";
