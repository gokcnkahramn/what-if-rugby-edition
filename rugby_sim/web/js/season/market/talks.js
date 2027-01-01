/** Talking to a player about a contract, with everything he can do beside it. */

import { $, esc, plural } from "../../core/html.js";
import { crest } from "../../core/pictures.js";
import { askFirst, closeWindow, openWindow, tell, windowHead, working } from "../../core/window.js";
import { askAbout, canDoHtml } from "../../components/about.js";
import { segments } from "../../components/choice.js";
import { fit } from "../../components/player_parts.js";
import { brief, money } from "../money.js";
import { nameOfCountry } from "./filters.js";

const LOWEST = .6, HIGHEST = 1.3, STEP = 1000, USUAL_YEARS = 2, RIVALS = 4;
const rounded = amount => Math.round(amount / STEP) * STEP;

/** "Openside Flanker, 27 years old, Scotland, Edinburgh Rugby, counts as a foreign player" */
const whoHtml = ({ natural_position: position, age, country, is_foreign: isForeign }, club) =>
  [position, age && `${age} years old`, nameOfCountry(country), esc(club || "without a club"), isForeign && "counts as a foreign player"].filter(Boolean).join(", ");

/** Who plays there now. */
const rivalsHtml = ({ natural_position: position }, squad) => `<div class="or"><b>Yours in his position</b>${squad.filter(({ positions }) => positions.includes(position)).sort((one, other) => other.natural_fit - one.natural_fit).slice(0, RIVALS)
  .map(one => `<p>${esc(one.name)}<span>${[one.age, one.years ? plural(one.years, "year") : "contract is over"].filter(Boolean).join(", ")}</span>${fit(one.natural_fit)}</p>`).join("") || "<p>Nobody</p>"}</div>`;

/** What else can happen to one of his own. */
const orHtml = ({ severance, is_marquee: isMarquee }, hasMarquee) => `<div class="or"><b>Or</b><button class="button" data-do="find-buyer">Offer him to other clubs</button>
  <button class="button" data-do="let-go">Let him go${severance ? ` for ${brief(severance)}` : ""}</button>
  ${hasMarquee ? `<button class="button" data-do="marquee" aria-pressed="${isMarquee}" title="His salary doesn't count against the salary cap">Marquee player</button>` : ""}</div>`;

/**
 * `done(words)`: the market isn't the same any more. `deal(what, key)`: what else can happen to
 * a player of his own, see `Market.deal`.
 */
export async function talkTo(market, key, { done, deal }) {
  const row = market.find(key), isOurs = market.isOurs(row), { window } = market;
  const known = await working("Looking him up", async () => { const { id, asks } = await market.about(key); return { asks, player: await askAbout(id) }; });
  if (!known) return;
  const { player } = known, left = market.roomFor(row), why = market.whyNot(row);
  let { asks } = known, years = Math.min(USUAL_YEARS, asks.length), salary = Math.min(asks[years - 1], Math.max(rounded(left), STEP)), answer = "", wants = null;

  const problem = amount => why || (amount > left ? `That is ${brief(amount - left)} more than your salary cap has left.` : "");
  const words = () => problem(salary) ? `<span class="problem">${esc(problem(salary))}</span>` : answer || `It would leave ${brief(left - salary)} of your salary cap.`;

  const contractHtml = () => `<div class="contract">
    <div class="big-numbers" style="--facts:3"><div><b>${brief(asks[years - 1])}</b><span>wants a year</span></div>
      <div><b>${isOurs ? brief(row.salary) : row.fee ? brief(row.fee) : "none"}</b><span>${isOurs ? "earns now" : "fee for his club"}</span></div>
      <div><b class="${row.years ? "" : "down"}">${row.years ? plural(row.years, "year") : "over"}</b><span>${isOurs || row.club ? "his contract" : "no contract"}</span></div></div>
    <div class="choice"><span><b>Your offer: for how long</b></span>${segments("years", asks.map((_, i) => [i + 1, plural(i + 1, "year")]), years)}</div>
    <label><span>A year</span><b class="number" id="offer-amount">${money(salary)}</b></label>
    <input type="range" id="offer" data-input="salary" min="${rounded(asks[years - 1] * LOWEST)}" max="${rounded(asks[years - 1] * HIGHEST)}" step="${STEP}" value="${salary}" aria-label="What he would earn a year">
    <p id="offer-words">${words()}</p>
    <footer>${wants ? `<button class="button" data-do="agree" ${problem(wants) ? "disabled" : ""}>Agree to ${money(wants)}</button>` : ""}<button class="continue" data-do="offer" ${problem(salary) ? "disabled" : ""}><span>${isOurs ? "Offer a new contract" : "Make the offer"}</span></button></footer>
    ${!isOurs ? rivalsHtml(row, window.squad) : window.kind === "summer" ? orHtml(row, window.has_marquee) : ""}</div>`;

  const send = async amount => {
    const says = await working("He thinks about it", () => market.offer(key, amount, years));
    if (!says) return;
    if (says.accepted || says.is_over) {
      closeWindow();
      return done(says.accepted ? `${row.name} ${isOurs ? "stays" : "signs"} for ${plural(years, "year")} and ${money(amount)} a year.` : `${row.name} doesn't want to talk to you any more in this window.`);
    }
    wants = says.asks;
    answer = `<b>That isn't enough. He wants ${money(wants)} a year.</b>`;
    ({ asks } = await market.about(key));
    draw();
  };

  const draw = () => openWindow(`${windowHead(player.name, whoHtml(row, isOurs ? window.club : row.club), true, crest(row.club || window.club, 34))}
    <div class="talks"><div class="profile">${canDoHtml(player)}</div>${contractHtml()}</div>`, { size: "wide", does: {
    years: ({ value }) => { years = +value; salary = Math.min(asks[years - 1], Math.max(rounded(left), STEP)); answer = ""; wants = null; draw(); },
    salary: value => {
      salary = +value;
      $("#offer-amount").textContent = money(salary);
      $("#offer-words").innerHTML = words();
      $("#window .continue").disabled = Boolean(problem(salary));
    },
    offer: () => send(salary), agree: () => send(wants),
    "find-buyer": async () => {
      if (!await deal("find_buyer", key)) return;
      closeWindow();
      const { club, fee } = market.window.offers.find(one => one.key === key);
      tell(`${club} would pay ${money(fee)} for ${row.name}.`);
    },
    "let-go": () => askFirst(`Let ${row.name} go?${row.severance ? ` His contract is paid off with ${money(row.severance)}.` : ""}`, "Let him go", () => deal("let_go", key)),
    marquee: async () => { if (await deal("marquee", row.is_marquee ? undefined : key)) closeWindow(); },
  } });
  draw();
}
