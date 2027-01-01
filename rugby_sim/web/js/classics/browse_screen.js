/** Real matches of the past, side by side and round and round, and the story of the one in the middle. */

import { $, esc } from "../core/html.js";
import { competitionLogo, crest, groundOf, showStadium } from "../core/pictures.js";
import { drawBar } from "../core/shell.js";
import { segments } from "../components/choice.js";
import { isWide } from "../components/columns.js";
import { dress } from "../components/kit.js";
import { shirt } from "../components/player_parts.js";
import { around, browse, inSight } from "../components/sideways.js";
import { star, stars } from "./stars.js";

const TIERS = [["3", "Three stars"], ["5", "Five stars"]];
const day = date => new Date(`${date}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

export class BrowseScreen {
  id = "classics";

  /** `classics`: all the matches, see classics.js. `play(match)`. */
  constructor({ frame, classics, play }) {
    Object.assign(this, frame, { classics, play });
    this.does = {
      ...frame.does,
      show: ({ index }) => this.goTo(+index),
      step: ({ by }) => this.step(+by),
      "most-stars": ({ value }) => classics.setMostStars(value),
      reset: () => classics.reset(),
    };
  }

  get tab() { return this.classics.tab; }
  get matches() { return this.classics.group; }
  get match() { return this.matches[this.classics.at]; }
  get most() { return this.classics.mostStars; }

  get earned() { return this.classics.all.reduce((sum, { best_stars: best }) => sum + Math.min(best, this.most), 0); }

  title() {
    return { picture: competitionLogo(this.classics.logoOf(this.match), 32), name: "Classic Matches", about: `${this.earned} of ${this.classics.all.length * this.most} stars` };
  }
  aside() { return `${this.earned ? '<button class="button" data-do="reset">Start again from no stars</button>' : ""}${segments("most-stars", TIERS, String(this.most))}`; }
  go() { return { label: "Play this match", does: () => this.play(this.match) }; }

  step(by) { this.goTo(around(this.classics.at + by, this.matches.length), by); }

  goTo(index, by = index > this.classics.at ? 1 : -1) {
    this.classics.at = index;
    drawBar();
    this.drawAll(by);
  }

  // -- the stage --------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = '<div class="carousel"><button class="turn" data-do="step" data-by="-1" aria-label="The one before">‹</button><div class="cards" id="cards"></div><button class="turn" data-do="step" data-by="1" aria-label="The next one">›</button></div><div class="years" id="years"></div><div class="stories" id="story"></div>';
    browse($("#cards", root), by => this.step(by));
    this.drawAll(0);
  }

  /** `by`: which way it moves, for the eye. */
  drawAll(by) {
    const { matches, match, classics } = this;
    dress({ name: match.home_name, short_code: match.home_code }, { name: match.away_name, short_code: match.away_code });
    showStadium(classics.groundOf(match) || groundOf(match.home_code));
    const reach = isWide() ? 3 : 2;
    $("#cards").innerHTML = `<div style="--from:${8 * Math.sign(by)}%">${inSight(matches, classics.at, reach).map(([one, index, offset]) => this.card(one, index, offset)).join("")}</div>`;
    $("#years").innerHTML = matches.map((one, i) =>
      `<button data-do="show" data-index="${i}" aria-pressed="${i === classics.at}" class="${one.best_stars ? "played" : ""}" title="${esc(one.display_name)}">${String(one.year).slice(2)}</button>`).join("");
    $("#story").innerHTML = this.story(match);
  }

  card(match, index, offset) {
    const middle = !offset, size = middle ? 74 : 46;
    const team = side => `<span class="team ${side}">${crest(match[`${side}_code`], size)}<b>${esc(match[`${side}_name`])}</b>${middle ? shirt("") : ""}</span>`;
    return `<button class="card ${middle ? "middle" : ""} away-${Math.abs(offset)}" data-do="show" data-index="${index}" ${middle ? 'aria-current="true"' : ""}>
      ${competitionLogo(this.classics.logoOf(match), middle ? 84 : 58)}<b>${esc(match.display_name)}</b>
      <span class="pair">${team("home")}<em>v</em>${team("away")}</span>${stars(Math.min(match.best_stars, this.most), this.most)}</button>`;
  }

  story(match) {
    const side = match.focus_team, name = match[`${side}_name`];
    const objective = ({ key, description }) => `<p>${star(match.best_objectives_passed.includes(key))}<span>${esc(description)}</span></p>`;
    return `<div class="panel"><header><b>What happened</b><span class="note">${[day(match.date), match.venue_name].filter(Boolean).map(esc).join(", ")}</span></header>
        <div class="body"><p class="real">${esc(match.real_score)}</p><p>${esc(match.blurb)}</p></div></div>
      <div class="panel ${side}"><header>${shirt("")}<b>You are ${esc(name)}</b><span class="note">${match.must_have_winner ? "there has to be a winner" : ""}</span></header>
        <div class="body objectives">${match.objectives.filter(({ tier }) => this.most > 3 || tier === "base").map(objective).join("")}</div></div>`;
  }
}
