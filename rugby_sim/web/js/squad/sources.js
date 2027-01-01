/**
 * Where players come from. A source is plain data that can be kept and sent around:
 * {kind: "nation", team: "IRE", season: "2026"}. Every kind has its own questions, asked one
 * after the other, because the seasons depend on the club and the squads on the year.
 */

import { getOnce, post } from "../core/api.js";

const byLabel = (one, other) => one[1].localeCompare(other[1]);
const latestFirst = years => years.map(year => [String(year), String(year)]).sort((one, other) => other[0] - one[0]);
const FIRST_YEAR = 2022, LAST_YEAR = 2026;

const leagues = async () => (await getOnce("/api/clubs")).leagues;
const clubsOf = async league => (await leagues()).find(({ key }) => key === league)?.clubs || [];

/** The seasons a club has real players for. */
async function clubSeasons({ league, team }) {
  const club = (await clubsOf(league)).find(({ code }) => code === team), years = [];
  for (let year = LAST_YEAR; year >= FIRST_YEAR; year--) {
    const after = !club?.first_season || year >= +club.first_season, before = !club?.last_season || year <= +club.last_season;
    if (after && before && !club?.excluded_seasons.includes(String(year))) years.push(year);
  }
  return latestFirst(years);
}

/** Squads of a tournament of the past, `address`: its endpoint. */
const pastTournament = (label, address, title) => ({
  label,
  questions: [
    ["year", async () => latestFirst((await getOnce(`${address}/years`)).years)],
    ["team", async ({ year }) => Object.keys((await getOnce(`${address}/${year}`)).squads).sort().map(name => [name, name])],
  ],
  players: async ({ year, team }) => (await getOnce(`${address}/${year}`)).squads[team],
  about: async ({ year, team }) => ({ name: team, code: team, words: `${title} ${year}` }),
});

export const KINDS = {
  nation: {
    label: "Country",
    questions: [
      ["team", async () => (await getOnce("/api/unions")).map(({ code, name }) => [code, name]).sort(byLabel)],
      ["season", async ({ team }) => latestFirst((await getOnce(`/api/union/${team}/seasons`)).years)],
    ],
    players: ({ team, season }) => getOnce(`/api/pool/${team}?season=${season}`),
    about: async ({ team, season }) => ({
      name: (await getOnce("/api/unions")).find(({ code }) => code === team)?.name || team, code: team, words: season,
    }),
  },
  club: {
    label: "Club",
    questions: [
      ["league", async () => (await leagues()).map(({ key, name }) => [key, name])],
      ["team", async ({ league }) => (await clubsOf(league)).map(({ code, name }) => [code, name])],
      ["season", clubSeasons],
    ],
    players: ({ team, season }) => getOnce(`/api/club_pool/${team}?season=${season}`),
    about: async ({ league, team, season }) => ({
      name: (await clubsOf(league)).find(({ code }) => code === team)?.name || team, code: team, words: season,
    }),
  },
  world_cup: pastTournament("World Cup squad", "/api/past/rwc", "World Cup"),
  six_nations: pastTournament("Six Nations squad", "/api/past/six_nations", "Six Nations"),
  rugby_championship: pastTournament("Rugby Championship squad", "/api/past/rugby_championship", "Rugby Championship"),
  dream_team: {
    label: "Dream Team of the Year",
    questions: [["year", async () => latestFirst((await getOnce("/api/dream_team/years")).years)]],
    players: ({ year }) => getOnce(`/api/dream_team/${year}`),
    about: async ({ year }) => ({ name: "World Rugby Dream Team", code: null, words: year }),
  },
  legends: {
    label: "Hall of Fame legends",
    questions: [],
    players: () => getOnce("/api/legends"),
    about: async () => ({ name: "Hall of Fame Legends", code: null, words: "all time" }),
  },
};

/**
 * The source with an answer to each of its questions, and the questions with what can be
 * answered: {source, asked: [[name, options], ...]}. An answer that isn't possible (any more)
 * becomes `first`'s or the first one.
 */
export async function answered(source, first = {}) {
  const complete = { kind: source.kind }, asked = [];
  for (const [name, options] of KINDS[source.kind].questions) {
    const possible = await options(complete);
    const fits = value => possible.some(([one]) => one === String(value));
    complete[name] = fits(source[name]) ? String(source[name]) : fits(first[name]) ? String(first[name]) : possible[0]?.[0];
    asked.push([name, possible]);
  }
  return { source: complete, asked };
}

/** Any country, club or squad of the same kind. */
export async function anyOther(kind) {
  let source = { kind };
  for (const [name, options] of KINDS[kind].questions) {
    const possible = await options(source);
    source = { ...source, [name]: possible[Math.floor(Math.random() * possible.length)]?.[0] };
  }
  return source;
}

/** {name, code, words} of who plays there. */
export const aboutSource = source => KINDS[source.kind].about(source);

const known = new Map();  // player id -> how good he is in every position

/** Its players, each of them with `fits` for all fifteen positions. */
export async function playersOf(source) {
  const players = await KINDS[source.kind].players(source);
  return withFits(players || []);
}

export async function withFits(players) {
  const unknown = players.filter(({ id }) => !known.has(id)).map(({ id }) => id);
  if (unknown.length) {
    const fits = await post("/api/fits", { player_ids: unknown });
    for (const [id, all] of Object.entries(fits)) known.set(+id, all);
  }
  return players.map(player => ({ ...player, fits: known.get(player.id) }));
}
