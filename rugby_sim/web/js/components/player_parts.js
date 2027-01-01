/** What is shown of a player, everywhere in the same way. Every number has one of five grades. */

export const SHIRT = "M8.2 2.2 4.6 3.7.9 8.6l3.4 3.2 1.9-1.6v11.6h11.6V10.2l1.9 1.6 3.4-3.2-3.7-4.9-3.6-1.5C14.9 4 9.1 4 8.2 2.2Z";

/** In the colours of the side it stands in (.home or .away). */
export const shirt = (number, extra = "") =>
  `<svg class="shirt ${extra}" viewBox="0 0 24 24" aria-hidden="true"><path d="${SHIRT}"/><text x="12" y="16.4">${number}</text></svg>`;

const grade = (value, steps) => 1 + steps.filter(step => value >= step).length;
const gradeOfRating = rating => grade(rating, [5, 6, 6.8, 7.6]);
export const gradeOfCondition = condition => grade(condition, [45, 60, 72, 85]);
export const gradeOfFit = fit => grade(fit, [50, 60, 68, 76]);
/** One of his abilities, 1 to 100. */
export const gradeOfAbility = ability => grade(ability, [40, 55, 70, 82]);

/** His match rating, 1 to 10. */
export const rating = value => value == null ? "" : `<span class="rating g${gradeOfRating(value)}">${value.toFixed(1)}</span>`;

/** How fresh he is, 0 to 100. */
export const condition = value =>
  `<span class="condition" style="--value:${value}%;--grade:var(--grade-${gradeOfCondition(value)})"><i></i><span class="number right">${Math.round(value)}</span></span>`;

/** How good he is, 0 to 100. */
export const fit = value => `<span class="number right fit" style="--grade:var(--grade-${gradeOfFit(value)})">${Math.round(value)}</span>`;

const LEVELS = ["very bad", "bad", "normal", "good", "very good"];

/** The form he comes into the match with, -2 to 2: an arrow. */
export function form(level = 0) {
  const color = level > 0 ? "var(--grade-5)" : level < 0 ? "var(--grade-1)" : "var(--text-3)";
  return `<svg class="form" viewBox="0 0 16 16" role="img"><title>Form: ${LEVELS[level + 2]}</title>
    <path transform="rotate(${-45 * level} 8 8)" d="M2 8h10M8.5 4.2 12.3 8l-3.8 3.8" fill="none" stroke="${color}" stroke-width="2"/></svg>`;
}

const MOUTHS = ["M5 12q3-4 6 0", "M5 11.4q3-2 6 0", "M5 10.8h6", "M5 10.2q3 2 6 0", "M5 9.6q3 4 6 0"];
const FACES = ["var(--grade-1)", "var(--grade-2)", "var(--text-3)", "var(--grade-4)", "var(--grade-5)"];

/** How he feels in the match, -2 to 2: a face. */
export const mood = (level = 0) => `
  <svg class="mood" viewBox="0 0 16 16" role="img"><title>Mood: ${LEVELS[level + 2]}</title>
    <g fill="none" stroke="${FACES[level + 2]}" stroke-width="1.4"><circle cx="8" cy="8" r="6.6"/><path d="${MOUTHS[level + 2]}"/></g>
    <g fill="${FACES[level + 2]}"><circle cx="5.8" cy="6.3" r=".95"/><circle cx="10.2" cy="6.3" r=".95"/></g></svg>`;

/** `backIn`: minutes until he may come back from the sin bin. */
export const card = (type, backIn) => type
  ? `<span class="card ${type}" title="${type === "red" ? "Sent off" : `Sin bin, ${backIn} minutes left`}">${type === "yellow" ? backIn : ""}</span>` : "";

export const tag = (letters, title) => `<span class="tag" title="${title}">${letters}</span>`;
