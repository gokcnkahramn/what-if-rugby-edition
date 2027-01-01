/** Every picture of the game: crests, competitions, trophies, boards and stadiums. */

import { getOnce } from "./api.js";
import { esc } from "./html.js";

const catalogue = {
  crests: {}, codes: {}, clubs: new Set(), colors: {}, awayColors: {}, kits: {}, competitions: {}, trophies: {}, boards: {},
  stadiums: {}, homes: {}, worldCups: {},
};

// Two sides that aren't a union or a club, with the badge they go by and what they wear.
const GREATS = [
  { fits: name => name === "Hall of Fame Legends" || name.endsWith("(Legends)"), badge: "hof", color: "#c39a3b" },
  { fits: name => name === "World Rugby" || name.startsWith("World Rugby Dream Team"), badge: "world_rugby", color: "#23408f" },
];

// The one competition that exists only here. Its boards are those of the Hall of Fame.
const DRAFT_CUP = { draft_cup: "/logos/draft_cup.png" };

/** A picture that is missing is only not shown, so nothing here may stop the game. */
export async function loadPictures() {
  const optional = path => getOnce(path).catch(() => ({}));
  const [teams, competitions, trophies, boards, stadiums] = await Promise.all(
    ["/api/logos", "/api/competition_logos", "/api/trophy_images", "/api/pitch_ad_boards", "/api/backgrounds"].map(optional));
  Object.assign(catalogue, {
    crests: teams.logos || {}, codes: teams.name_to_code || {}, clubs: new Set(teams.clubs), colors: teams.colors || {},
    awayColors: teams.away_colors || {}, kits: teams.patterns || {}, competitions: { ...competitions.logos, ...DRAFT_CUP },
    trophies: { ...trophies.images, ...DRAFT_CUP }, boards: { ...boards.boards, draft_cup: boards.boards?.hof },
    stadiums: stadiums.backgrounds || {}, homes: stadiums.homes || {}, worldCups: stadiums.world_cups || {},
  });
}

// A team is given by its name, by its code, or as a match has it: {name, short_code}. Somebody
// may have named his team himself, then the code says whose shirts it wears.
const nameOf = team => (typeof team === "object" ? team?.name : team) || "";
const greatsOf = team => GREATS.find(({ fits }) => fits(nameOf(team)));
const isKnown = code => Boolean(catalogue.crests[code] || catalogue.colors[code]);
const ownNames = {};
export const codeOf = team => !greatsOf(team) && [nameOf(team), catalogue.codes[nameOf(team)], ownNames[nameOf(team)], team?.short_code].find(isKnown) || null;

/** Teams somebody has given a name himself: {name: the code of its crest and its shirts}. */
export const knowTeams = codes => Object.assign(ownNames, codes);

function crestSource(team) {
  const greats = greatsOf(team);
  return greats ? catalogue.competitions[greats.badge] : catalogue.crests[codeOf(team)];
}

const plate = (source, size, extra) => source
  ? `<span class="crest ${extra}" style="--crest:${size}px"><img src="${source}" alt=""></span>`
  : `<span class="crest none ${extra}" style="--crest:${size}px"></span>`;

/** So many teams that have a crest and colours of their own, by their codes. `but`: not these. */
export function anyTeams(count, but = []) {
  const left = [...new Set(Object.values(catalogue.codes))].filter(code => catalogue.crests[code] && catalogue.colors[code] && !but.includes(code));
  return Array.from({ length: count }, () => left.splice(Math.floor(Math.random() * left.length), 1)[0]);
}

/** The team that goes by this code. */
export const nameOfCode = code => Object.keys(catalogue.codes).find(name => catalogue.codes[name] === code) || code;

/** On a light plate, because many crests are dark. */
export const crest = (team, size = 28, extra = "") => plate(crestSource(team), size, extra);
export const competitionLogo = (code, size = 28, extra = "") => plate(catalogue.competitions[code], size, extra);
export const hasCompetitionLogo = code => Boolean(catalogue.competitions[code]);

/** The code of a competition's logo: the World Cups have one of their own every time. */
export const logoOf = (code, year) => [`${code}_${year}`, `rwc_${year}`].find(own => code === "world_cup" && catalogue.competitions[own]) || code;

export const trophy = (id, extra = "") => {
  const source = catalogue.trophies[id] || catalogue.competitions[id];
  return source ? `<img class="trophy ${extra}" src="${source}" alt="">` : "";
};

export const boardSource = code => catalogue.boards[code] || null;

/** Not a country, and none of the sides that are put together for a tour. */
export const isClub = team => catalogue.clubs.has(codeOf(team));

/** {color, pattern} of a team's shirt, or of its away shirt. */
export function kitOf(team, away) {
  const code = codeOf(team), kit = catalogue.kits[code];
  return {
    color: (away && catalogue.awayColors[code]) || catalogue.colors[code] || greatsOf(team)?.color || null,
    pattern: kit ? kit[away ? "away" : "home"] : null,
  };
}

// -- the stadium behind every screen --------------------------------------------------

// Grounds that go by another name now, or stand where the old one stood.
const NOW_CALLED = { millennium_stadium: "principality_stadium", stadium_australia: "anz_stadium_australia", lansdowne_road: "aviva_stadium" };
let shown = null;

/** The photo of a ground, if there is one. */
export const stadiumFor = venue => [venue, NOW_CALLED[venue]].find(key => catalogue.stadiums[key]) || null;

const oneOf = keys => keys[Math.floor(Math.random() * keys.length)] || null;
const largeOnes = () => Object.keys(catalogue.stadiums).filter(key => catalogue.stadiums[key].large);

/** The ground of a team's home matches, if there is a photo of it. */
export const groundOf = team => catalogue.homes[codeOf(team)] || null;

/** Where two teams meet. `host`: the name of the one that is really at home. If nobody is, a large ground that is neither's. */
export function groundFor(home, away, host) {
  if (host) return groundOf(nameOf(away) === host ? away : home);
  const own = [home, away].map(groundOf);
  return oneOf(largeOnes().filter(key => !own.includes(key)));
}

/** A large ground in the country where this World Cup is played. */
export const worldCupGround = year => oneOf(catalogue.worldCups[year] || []);

/** Shows this ground, or any other large one than the last. Answers which. */
export function showStadium(ground = null) {
  const large = largeOnes();
  const key = catalogue.stadiums[ground] ? ground : oneOf(large.filter(key => key !== shown)) || large[0];
  if (!key) return null;
  shown = key;
  document.documentElement.style.setProperty("--photo", `url("${catalogue.stadiums[key].url}")`);
  return key;
}

const stadiumShown = () => catalogue.stadiums[shown] || null;

/** Every photo has a licence that asks for these words next to it. */
export function photoCredit(photo = stadiumShown()) {
  if (!photo) return "";
  const credit = esc(`${photo.caption}: ${photo.author} (${photo.license}), via Wikimedia Commons`);
  return `<small class="credit" title="${credit}">${credit}</small>`;
}
