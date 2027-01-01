/** A club's transfer window: who stays, who comes, and whether the money is enough. */

import { getOnce } from "../../core/api.js";
import { $, esc, plural } from "../../core/html.js";
import { crest } from "../../core/pictures.js";
import { shortPosition } from "../../core/rugby.js";
import { drawAgain, drawFrame } from "../../core/shell.js";
import { askFirst, tell, working } from "../../core/window.js";
import { byColumns } from "../../components/columns.js";
import { tableIn } from "../../components/pages.js";
import { fit } from "../../components/player_parts.js";
import { brief, money } from "../money.js";
import { FIRST, filtersHtml, found, nameOfCountry, sortBy, sorted } from "./filters.js";
import { budgetHtml, dealsTable, offersHtml } from "./side.js";
import { talkTo } from "./talks.js";

const N = "number right";
const NAME = row => `<b>${esc(row.name)}</b>`, AT = row => shortPosition(row.natural_position);

export async function drawMarket(root, hub) {
  const { running } = hub, { market } = running;
  hub.filters ||= { ...FIRST };
  hub.order ||= { sort: "natural_position", down: false };
  if (!market.window) {
    const known = await working("Asking who can be had", () => Promise.all([getOnce("/api/clubs"), market.load()]));
    if (!known) return;
    hub.leagues = known[0].leagues;
    return drawAgain();
  }
  const { window } = market, over = window.squad.filter(({ years }) => !years).length;
  root.innerHTML = `
    <div class="panel"><header>${crest(window.club, 20)}<b>Your squad</b><span class="note">${plural(window.squad.length, "player")}</span>${over ? `<button class="button small" data-do="renew-all" title="The best first, as far as your salary cap allows">Renew ${plural(over, "contract")}</button>` : ""}</header><div class="pages" id="own-squad"></div></div>
    <div class="panel"><header><b>${window.kind === "joker" ? "Players without a club" : "The market"}</b><span class="note" id="found"></span></header>${filtersHtml(hub.filters, market, hub.leagues)}<div class="pages" id="market-table"></div></div>
    <div class="column">${budgetHtml(window)}${window.offers.length ? offersHtml(window) : ""}
      <div class="panel"><header><b>In this window</b></header><div class="pages" id="deals"></div></div></div>`;
  tableIn(root, "#own-squad", squadTable(window.squad, hub.order));
  tableIn(root, "#deals", dealsTable(window));
  hub.table = tableIn(root, "#market-table", marketTable(market, hub.filters));
  fillMarket(hub);
}

const toTalk = ({ key }) => `data-do="talk" data-key="${key}"`;

function squadTable(squad, order) {
  const head = (key, label, title) => sortBy("own", key, label, order, title);
  return byColumns([
    [head("natural_position", "Pos."), "38px", AT, "muted"], [head("name", "Player"), "minmax(0, 1fr)", row => `${NAME(row)}${row.is_marquee ? '<span class="marquee" title="Your marquee player: his salary is outside of the cap">★</span>' : ""}`, "team"],
    [head("age", "Age"), "34px", ({ age }) => age ?? "", N], [head("natural_fit", "Fit"), "32px", row => fit(row.natural_fit), "right"], [head("salary", "Salary"), "54px", ({ salary }) => brief(salary), N],
    [head("years", "Years", "So many seasons his contract goes on, with the next one"), "42px", ({ years }) => years || '<span class="down">over</span>', N],
  ], { rows: sorted(squad, order.sort, order.down), data: toTalk, least: 24, most: 27 });
}

/** In the middle of a season nobody of them has a club. */
function marketTable(market, filters) {
  const head = (key, label, title) => sortBy("market", key, label, filters, title), haveClubs = market.window.kind === "summer";
  const country = [head("country", "Country"), haveClubs ? "minmax(0, .7fr)" : "minmax(0, 1fr)", ({ country: code }) => nameOfCountry(code), `muted ${haveClubs ? "wide" : ""}`];
  return byColumns([
    [head("natural_position", "Pos."), "38px", AT, "muted"], [head("name", "Player"), "minmax(0, 1.15fr)", row => `${NAME(row)}${row.wants_to_come ? '<span class="wants" title="He really went to your club this summer">wants to come</span>' : ""}`, "team"],
    [head("age", "Age"), "34px", ({ age }) => age ?? "", N], country,
    ...(haveClubs ? [[head("club", "Club"), "minmax(0, 1fr)", ({ club }) => club ? `${crest(club, 18)}<span class="muted">${esc(club)}</span>` : '<span class="muted">none</span>', "team"]] : []),
    [head("natural_fit", "Fit"), "32px", row => fit(row.natural_fit), "right"], [head("asks", "Asks for", "A year, for a contract over one year"), "58px", ({ asks }) => brief(asks), N],
    ...(haveClubs ? [[head("fee", "Fee", "What his club wants"), "50px", ({ fee }) => fee ? brief(fee) : '<span class="muted">free</span>', N]] : []),
  ], { rows: [], data: toTalk, classes: row => market.whyNot(row) || row.asks > market.window.room ? "cannot" : "", least: 24, most: 27 });
}

/** The rows alone, so that the field somebody is typing in stays as it is. */
function fillMarket({ table, filters, running: { market } }) {
  table.rows = found(market, filters);
  table.empty = filters.possible ? "Nobody like that fits into your salary cap and your budget." : "Nobody like that is on the market.";
  table.goTo(0);
  $("#found").textContent = `${table.rows.length.toLocaleString("en-GB")} of ${plural(market.targets.length, "player")}`;
}

// -- what can be done -----------------------------------------------------------------------------------------

export function marketActions(hub) {
  const market = () => hub.running.market, nameOf = key => market().find(key).name;
  const filter = change => { Object.assign(hub.filters, change); fillMarket(hub); };
  const deal = async (what, key) => { const done = await working("One moment", async () => { await market().deal(what, key); return true; }); if (done) drawAgain(); return done; };
  return {
    search: value => filter({ search: value }), filter: (value, { dataset: { name } }) => filter({ [name]: value }),
    possible: () => { hub.filters.possible = !hub.filters.possible; drawAgain(); },
    sort: ({ list, by }) => {
      const order = list === "own" ? hub.order : hub.filters;
      // Numbers begin with the highest, words with A. Once more turns it round.
      Object.assign(order, order.sort === by ? { down: !order.down } : { sort: by, down: !["name", "club", "natural_position", "years"].includes(by) });
      drawAgain();
    },
    talk: ({ key }) => talkTo(market(), key, { done: words => { drawFrame(); drawAgain(); tell(words); }, deal }),
    "renew-all": () => {
      const over = market().window.squad.filter(({ years }) => !years), sum = over.reduce((all, { asks }) => all + asks, 0);
      askFirst(`Give ${plural(over.length, "player")} a new contract over two years? They want about ${brief(sum)} a year together, and you have ${brief(market().window.room)}.`, "Renew their contracts", async () => {
        const renewed = await working("They read what they sign", () => market().renewAll());
        if (renewed === undefined) return;
        drawAgain();
        tell(renewed < over.length ? `${plural(renewed, "player")} signed. Your salary cap had nothing left for the others.` : "Everybody has signed.");
      });
    },
    sell: ({ key }) => {
      const { club, fee } = market().window.offers.find(one => one.key === key), name = nameOf(key);
      askFirst(`Sell ${name} to ${club} for ${money(fee)}?`, "Sell him", () => deal("sell", key));
    },
    refuse: ({ key }) => deal("refuse", key),
  };
}
