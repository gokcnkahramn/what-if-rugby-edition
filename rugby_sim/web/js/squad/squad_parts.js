/** A squad as it is shown everywhere: on the pitch, and line by line. */

import { UNITS, fitAt, sheetNames, shortPosition } from "../core/rugby.js";
import { teamOnPitch } from "../components/pitch.js";
import { versus } from "../components/versus.js";

/**
 * Every shirt is a button that calls the screen's `place` with its position. `active`: the
 * position that is open. `shows`: false if it stays a secret how good they are.
 */
export function squadOnPitch(side, squad, { active = null, shows = true } = {}) {
  const names = sheetNames(squad.everybody);
  return teamOnPitch(side, position => {
    const man = squad.slots[position], open = position === active ? "active" : "", data = `data-do="place" data-position="${position}"`;
    return man ? { name: names[man.name] + (man === squad.captain ? " (c)" : ""), value: shows ? fitAt(man, position) : null, classes: open, data }
      : { name: shortPosition(position), classes: `slot-empty ${open}`, data };
  });
}

/** A number for the eye: nobody there yet is a dash. */
export const whole = number => number == null ? "–" : Math.round(number);

/** How strong its lines are. `lines`: [[label, numbers of the shirts], ...]. */
export const lineBars = (squad, lines = UNITS) => `<div class="units">${lines.map(([label, numbers]) =>
  `<div><span class="muted">${label}</span><i style="--value:${squad.strength(numbers) || 0}%"></i><span class="number right">${whole(squad.strength(numbers))}</span></div>`).join("")}</div>`;

/** Two squads line by line. */
export const linesCompared = (one, other) => versus([...UNITS, ["Starting XV", undefined]].map(([label, numbers]) =>
  [label, Math.round(one.strength(numbers)), Math.round(other.strength(numbers))]));
