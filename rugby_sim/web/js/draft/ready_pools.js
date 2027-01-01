/** Pools that are worth a draft without adding one squad after the other. */

const countries = (codes, season = "2026") => codes.map(team => ({ kind: "nation", team, season }));
const dreamTeams = years => years.map(year => ({ kind: "dream_team", year }));
const champions = squads => squads.map(([year, team]) => ({ kind: "world_cup", year, team }));

/** [name, what is in it, logo of the competition, sources] */
export const READY_POOLS = [
  ["The greatest of all time", "The Hall of Fame and five Dream Teams of the Year", "hof",
    [{ kind: "legends" }, ...dreamTeams(["2025", "2024", "2023", "2022", "2021"])]],
  ["World champions", "The squads that won the World Cup, 1995 to 2023", "world_cup",
    champions([["1995", "South Africa"], ["1999", "Australia"], ["2003", "England"], ["2007", "South Africa"], ["2011", "New Zealand"], ["2015", "New Zealand"], ["2019", "South Africa"], ["2023", "South Africa"]])],
  ["Six Nations 2026", "England, France, Ireland, Italy, Scotland and Wales", "six_nations", countries(["ENG", "FRA", "IRE", "ITA", "SCO", "WAL"])],
  ["Rugby Championship 2026", "Argentina, Australia, New Zealand and South Africa", "rugby_championship", countries(["ARG", "AUS", "NZL", "RSA"])],
];
