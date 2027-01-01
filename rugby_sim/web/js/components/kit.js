/** What the two sides of a match wear: real colours and real patterns, on every shirt they appear on. */

import { codeOf, isClub, kitOf } from "../core/pictures.js";
import { brightness, lookAlike, mixed, visible } from "./colors.js";
import { SHIRT } from "./player_parts.js";

const PLAIN = { home: "#2fae74", away: "#74acdf" };  // for a side that has no colours of its own

/** Dresses everything with the classes .home and .away. The names of the teams, or their codes. */
export function dress(home, away) {
  const kits = worn(home, away);
  document.getElementById("kits")?.remove();
  document.body.insertAdjacentHTML("afterbegin", `<svg id="kits" width="0" height="0" aria-hidden="true"><defs>
    ${patternSvg("home", kits.home)}${patternSvg("away", kits.away)}</defs></svg>`);
  for (const side of ["home", "away"]) {
    for (const [name, value] of Object.entries(inks(kits[side]))) document.documentElement.style.setProperty(`--${side}${name}`, value);
  }
}

/** The shirt of a team, also when it doesn't play now: its own, or the one for other grounds. */
export function shirtOf(team, { number = "", away = false } = {}) {
  const kit = away ? awayShirt(team) : ownShirt(team), name = `of-${codeOf(team) || String(team).replace(/\W/g, "")}${away ? "-away" : ""}`;
  const { "-edge": edge, "-ink": ink, "-halo": halo } = inks(kit);
  return `<svg class="shirt" viewBox="0 0 24 24" aria-hidden="true"><defs>${patternSvg(name, kit)}</defs>
    <path d="${SHIRT}" style="fill:url(#kit-${name});stroke:${edge}"/>${number ? `<text x="12" y="16.4" style="fill:${ink};stroke:${halo}">${number}</text>` : ""}</svg>`;
}

// `as`: a side without colours of its own gets those of the place where it plays.
const colored = (kit, as) => ({ ...kit, color: kit.color || PLAIN[as] });
const ownShirt = (team, as = "home") => colored(kitOf(team, false), as);
const awayShirt = team => colored(kitOf(team, true), "away");

/**
 * What the two sides put on. The hosts wear their own shirt. A club travels in its away shirt,
 * a country in its own, and takes the other one if it looks like the hosts in that. If it does
 * in both, the hosts change: that's what they do for the Lions, who have only one.
 */
function worn(hosts, visitors) {
  const ours = [ownShirt(hosts), awayShirt(hosts)], theirs = [ownShirt(visitors, "away"), awayShirt(visitors)];
  if (isClub(visitors)) theirs.reverse();
  const pairs = ours.flatMap(home => theirs.map(away => ({ home, away })));
  return pairs.find(({ home, away }) => !lookAlike(home.color, away.color)) || { home: ours[0], away: inAnotherShade(theirs[0]) };
}

const inAnotherShade = kit => ({ ...kit, color: mixed(kit.color, brightness(kit.color) > .25 ? "#000000" : "#ffffff", .45) });

/** The colours that go with a kit: for bars and lines, and for the number on the shirt. */
function inks({ color, pattern }) {
  const patterned = isPatterned(pattern), seen = patterned && UNDER_THE_NUMBER.has(pattern.type) ? mixed(color, pattern.colors[0], .5) : color;
  const light = brightness(seen) > .4;
  return {
    "": visible(color),
    "-ink": light ? "#14233a" : "#ffffff",
    "-halo": patterned ? (light ? "#ffffff" : mixed(color, "#000000", .35)) : "transparent",
    "-edge": brightness(color) < .05 ? "rgba(255, 255, 255, .5)" : "rgba(0, 0, 0, .35)",
  };
}

// What covers half of a shirt, its middle too. Of the others the number hardly touches anything.
const UNDER_THE_NUMBER = new Set(["yatay_cizgi", "dikey_cizgi", "kareli", "yarim", "ceyrek"]);
const isPatterned = pattern => Boolean(pattern && DRAWN[pattern.type]);

// -- the patterns, in the box of 24 by 24 that a shirt is drawn in ------------------------

const FOUR_ACROSS = [2.4, 7.4, 12.4, 17.4], FOUR_ALONG = [3.2, 8, 12.8, 17.6];
const area = (shape, color) => `<path d="${shape}" fill="${color}"/>`;

/** By the names the kits have in data/sources/*_kit_patterns.py. */
const DRAWN = {
  yatay_cizgi: ([color]) => FOUR_ACROSS.map(y => area(`M0 ${y}h24v2.5H0z`, color)).join(""),
  dikey_cizgi: ([color]) => FOUR_ALONG.map(x => area(`M${x} 0h2.4v24h-2.4z`, color)).join(""),
  kareli: ([color]) => FOUR_ACROSS.map((y, row) =>
    FOUR_ALONG.map(x => area(`M${x + (row % 2) * 2.4} ${y}h2.4v5h-2.4z`, color)).join("")).join(""),
  yarim: ([color]) => area("M12 0h12v24H12z", color),
  ceyrek: ([one, two = one, three = one, four = two]) =>
    area("M12 0h12v12H12z", one) + area("M0 12h12v12H0z", two) + area("M12 12h12v12H12z", four === two ? three : four),
  v_yaka_bant: ([color]) => area("M7 2.4 12 9.6 17 2.4h-2.6L12 6 9.6 2.4z", color),
  capraz_bant: ([color]) => area("M4.6 3.7 8.2 2.2 18 17v4.8z", color),
  yan_panel: ([color]) => area("M6.2 9h2.4v13H6.2zM15.4 9h2.4v13h-2.4z", color),
  gogus_bandi: ([upper, lower = upper]) => area("M0 10.6h24v2.4H0z", upper) + area("M0 13h24v2.4H0z", lower),
  omuz: ([color]) => area("M0 0h24v8.2H0z", color),
  desenli: ([color]) => FOUR_ALONG.map((x, column) =>
    FOUR_ACROSS.map(y => area(`M${x + (column % 2)} ${y}l1.1 1.1-1.1 1.1-1.1-1.1z`, color)).join("")).join(""),
};

const patternSvg = (name, { color, pattern }) => `
  <pattern id="kit-${name}" patternUnits="userSpaceOnUse" width="24" height="24">
    ${area("M0 0h24v24H0z", color)}${isPatterned(pattern) ? DRAWN[pattern.type](pattern.colors) : ""}</pattern>`;
