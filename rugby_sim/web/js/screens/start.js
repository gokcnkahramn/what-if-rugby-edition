/** The first screen: go on with a game, begin a new one, look at the trophies. */

import { get } from "../core/api.js";
import { TROPHIES, trophiesWon } from "../core/cabinet.js";
import { esc } from "../core/html.js";
import { competitionLogo, crest, groundOf, hasCompetitionLogo, logoOf, photoCredit, showStadium, trophy } from "../core/pictures.js";
import { show } from "../core/shell.js";
import { dress } from "../components/kit.js";
import { shirt } from "../components/player_parts.js";
import { clockText } from "../match/clock.js";
import { MODES, goOn } from "../modes.js";
import { savedGames } from "../saved/saved_games.js";

const crests = codes => codes.map(code => crest(code, 48)).join("");
const logos = codes => codes.map(code => competitionLogo(code, 48)).join("");

/** [mode, what it is, its pictures] */
const TILES = () => [
  ["friendly", "Two squads of any country, club or era", crests(["IRE", "ARG", "NZL", "RSA", "FRA"])],
  ["tournament", "World Cups, championships and leagues, round by round", logos(["world_cup_2027", "six_nations", "rugby_championship", "champions_cup", "autumn_nations_series"])],
  ["season", "A country or a club, one season after the other", logos(["top14", "premiership", "urc", "super_rugby", "japan_league_one"])],
  ["classics", "Real matches from the past, with a new ending", logos(["rwc_1995", "rwc_2003", "rwc_2011", "rwc_2019", "rwc_2023"])],
  ["draft", "Take turns to pick from the greatest of all time", competitionLogo("hof", 74)],
  ["cup", "Your draft against stronger and stronger teams", trophy("draft_cup", "large")],
];
const RIVALS = [["IRE", "NZL"], ["RSA", "NZL"], ["ENG", "FRA"], ["SCO", "ENG"], ["WAL", "IRE"], ["ARG", "AUS"], ["FRA", "RSA"], ["AUS", "ENG"]];
const SAVES_SHOWN = 3;

const start = {
  id: "start",
  mode: "home",
  rivals: RIVALS[Math.floor(Math.random() * RIVALS.length)],
  left: null,  // the game somebody has left last, if it goes on with a match or with a summer
  saves: [],

  draw(root) {
    root.innerHTML = `<div class="next-match">${this.left ? this.leftHtml() : this.proposalHtml()}<div class="saved">${this.saves.map((save, i) => this.saveHtml(save, i)).join("")}</div></div>
      <div class="new-game">${TILES().filter(([mode]) => MODES[mode]).map(([mode, about, pictures]) =>
        `<button class="tile" data-do="open-mode" data-mode="${mode}"><b>${MODES[mode].label}</b><span>${about}</span><i>${pictures}</i></button>`).join("")}</div>
      ${this.shelfHtml()}${photoCredit()}`;
  },

  /** Who is on the big button. A season without a next match has only its own team. */
  get teams() {
    if (!this.left) return this.rivals;
    const { match, fixture, my_team: mine } = this.left, next = match || fixture;
    return next ? [next.home, next.away] : [mine];
  },

  /** The next match of a game, the one it was left in the middle of, or what a season waits for. */
  leftHtml() {
    const { title, stage, page, match, fixture, code, year } = this.left, { score, ...clock } = match || fixture || {};
    const now = clock.kicked_off ? `${score.join("–")}, ${clockText(clock)}` : this.teams.length > 1 && "not kicked off yet";
    return this.bigHtml(page?.occasion?.name || title, [stage, now].filter(Boolean).join(", "), page?.occasion?.competition || logoOf(code, year), "Go on", "go-on");
  },

  proposalHtml() {
    return this.bigHtml("A quick match", "The computer picks both squads, you change what you like", "international_test_matches", "Play", "quick-match");
  },

  bigHtml(name, about, competition, button, does) {
    const sides = this.teams.map((team, i) => `<span class="${i ? "away" : "home"}">${crest(team, 72)}<b>${esc(team.name || this.names?.[team] || team)}</b><i>${shirt(10)}</i></span>`);
    return `<div class="occasion">${hasCompetitionLogo(competition) ? competitionLogo(competition, 58) : ""}<p><b>${esc(name)}</b><span>${esc(about)}</span></p></div>
      <div class="sides${sides.length < 2 ? " alone" : ""}">${sides.join("<em>v</em>")}</div>
      <button class="continue" data-do="${does}"><span>${button}</span><span aria-hidden="true">▶</span></button>`;
  },

  saveHtml({ picture, title, about }, i) {
    return `<button data-do="open-save" data-save="${i}">${picture}<span><b>${esc(title)}</b>${esc(about)}</span></button>`;
  },

  shelfHtml() {
    const won = trophiesWon(), wonFirst = [...TROPHIES].sort(([one], [other]) => Boolean(won[other]) - Boolean(won[one]));
    return `<button class="shelf" data-do="open-mode" data-mode="trophies"><span><b>Trophies</b>${Object.keys(won).length} of ${TROPHIES.length} won</span>${wonFirst.map(([id]) => trophy(id, won[id] ? "won" : "")).join("")}</button>`;
  },

  does: {
    "go-on": () => goOn(start.left),
    "quick-match": () => MODES.friendly.quick(...start.rivals),
    "open-save": ({ save }) => goOn(start.saves[save]),
  },
};

/** What can be gone on with. The last one gets the big button, if a match is next in it or it is a season. */
async function lookForGames() {
  const [last, ...others] = (await savedGames().catch(() => [])).filter(({ finished }) => !finished);
  start.left = last?.match || last?.fixture || last?.mode === "season" ? last : null;
  start.saves = [...(last && !start.left ? [last] : []), ...others].slice(0, SAVES_SHOWN);
}

export async function openStart() {
  start.names ||= Object.fromEntries((await get("/api/unions").catch(() => [])).map(({ code, name }) => [code, name]));
  await lookForGames();
  const [home, away = home] = start.teams;
  dress(home, away);
  showStadium(groundOf(home));
  show(start);
}

