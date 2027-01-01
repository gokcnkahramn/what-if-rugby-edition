/** Looking for somebody among some thousand players. */

import { esc, optionsHtml } from "../../core/html.js";
import { nameOfCode } from "../../core/pictures.js";
import { POSITIONS } from "../../core/rugby.js";

const AGES = [["", "Any age"], ["0-21", "21 or younger"], ["22-25", "22 to 25"], ["26-29", "26 to 29"], ["30-99", "30 or older"]];
export const FIRST = { search: "", position: "", from: "", age: "", country: "", possible: true, sort: "natural_fit", down: true };

/** Countries without a team of their own in the game have no name here. */
export const nameOfCountry = code => code && nameOfCode(code) !== code ? esc(nameOfCode(code)) : "";

/** Where they come from: not only leagues. */
const FROM = { free: ({ fee }) => !fee, club: ({ club }) => !club, wants: ({ wants_to_come: wants }) => wants };

/** `leagues`: [{key, name}, ...]. */
export function filtersHtml({ search, position, from, age, country, possible }, { targets }, leagues) {
  const there = new Set(targets.map(({ league }) => league)), flags = [...new Set(targets.map(one => one.country))].filter(nameOfCountry);
  const choice = (name, label, options, chosen) => `<select class="pick" data-change="filter" data-name="${name}" aria-label="${label}">${optionsHtml(options, chosen)}</select>`;
  return `<div class="filters"><input data-input="search" placeholder="Search a name or a club" value="${esc(search)}" aria-label="Search a name or a club">
    ${choice("position", "Position", [["", "Every position"], ...POSITIONS.map(one => [one, one])], position)}
    ${there.size > 1 ? choice("from", "Club", [["", "Every club"], ...(targets.some(FROM.wants) ? [["wants", "Wants to come to you"]] : []), ["free", "Costs no fee"], ["club", "Without a club"],
      ...leagues.filter(({ key }) => there.has(key)).map(({ key, name }) => [key, name])], from) : ""}
    ${choice("age", "Age", AGES, age)}
    ${choice("country", "Country", [["", "Every country"], ...flags.map(code => [code, nameOfCode(code)]).sort((one, other) => one[1].localeCompare(other[1]))], country)}
    <button class="button" data-do="possible" aria-pressed="${possible}" title="Who fits into your budget, your salary cap and your foreign players">Possible for you</button></div>`;
}

/** Who is meant, in the order that is wanted. */
export function found(market, { search, position, from, age, country, possible, sort, down }) {
  const words = search.trim().toLowerCase(), [youngest, oldest] = age ? age.split("-").map(Number) : [0, Infinity], comes = FROM[from] || (({ league }) => league === from);
  const rows = market.targets.filter(one => (!words || `${one.name} ${one.club}`.toLowerCase().includes(words)) && (!position || one.positions.includes(position)) && (!from || comes(one))
    && (!age || one.age !== null && one.age >= youngest && one.age <= oldest) && (!country || one.country === country)
    && (!possible || !market.whyNot(one) && one.asks <= market.window.room));
  return sorted(rows, sort, down);
}

/** By a number or a word of each row; whatever isn't known comes last. */
export function sorted(rows, by, down) {
  const value = row => by === "natural_position" ? POSITIONS.indexOf(row.natural_position) : row[by], order = down ? -1 : 1;
  return [...rows].sort((one, other) => {
    const [a, b] = [value(one), value(other)];
    if (a === null || b === null || a === b) return (a === null) - (b === null) || other.natural_fit - one.natural_fit;
    return order * (typeof a === "string" ? a.localeCompare(b) : a - b);
  });
}

/** The heading of a column that sorts. `list`: which table it is. */
export const sortBy = (list, key, label, { sort, down }, title = "") =>
  `<button data-do="sort" data-list="${list}" data-by="${key}" aria-pressed="${sort === key}" ${title ? `title="${title}"` : ""}>${label}${sort === key ? (down ? " ▾" : " ▴") : ""}</button>`;
