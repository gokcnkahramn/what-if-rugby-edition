/** The four matches of the Draft Cup, and a look at whoever waits in them. */

import { esc } from "../core/html.js";
import { crest, showStadium, trophy } from "../core/pictures.js";
import { shortPosition } from "../core/rugby.js";
import { drawAgain } from "../core/shell.js";
import { dress, shirtOf } from "../components/kit.js";
import { fit, shirt } from "../components/player_parts.js";
import { lineBars, linesCompared, squadOnPitch, whole } from "../squad/squad_parts.js";

export class SeriesScreen {
  id = "series";

  /** `cup`: see cup.js. */
  constructor({ frame, cup }) {
    Object.assign(this, frame, { cup, looksAt: cup.isOver ? 0 : cup.number });
    this.does = { ...frame.does, team: ({ team }) => { this.looksAt = +team; drawAgain(); } };
  }

  title() { return { picture: trophy("draft_cup", "small"), name: "Draft Cup", about: `${this.cup.state.cup.venue.name}, ${this.cup.state.cup.venue.city}` }; }

  go() {
    const { cup } = this;
    return cup.isOver ? { label: "New draft", does: () => cup.again() } : { label: `${cup.isOn ? "Back to" : "To"} match ${cup.number}`, does: () => cup.play() };
  }

  draw(root) {
    const { cup, looksAt } = this, [ours, ...theirs] = cup.teams, squad = cup.teams[looksAt], side = looksAt ? "away" : "home";
    dress(ours.code, theirs[(looksAt || cup.number) - 1].code);
    showStadium(cup.state.cup.venue.slug);
    root.innerHTML = `
      <div class="panel"><div class="cup-head">${trophy("draft_cup")}<p><b>${this.words()}</b><span>${cup.wins} of ${cup.matches} won</span></p></div>
        <div class="opponents">${cup.teams.map((team, i) => this.teamHtml(team, i)).join("")}</div></div>
      <div id="squad-pitch">${squadOnPitch(side, squad)}</div>
      <div class="panel ${side}"><header>${crest(squad.code, 20)}<b>${esc(squad.name)}</b><span class="note">${looksAt ? "against yours" : "line by line"}</span></header>
        ${looksAt ? linesCompared(ours, squad) : lineBars(squad)}
        <header><b>Bench</b></header>
        <div class="players bench">${squad.bench.map((man, i) => `<div>${shirt(16 + i)}<span class="name">${esc(man.name)}</span><span class="position">${shortPosition(man.natural_position)}</span>${fit(man.natural_fit)}</div>`).join("")}</div></div>`;
  }

  words() {
    const { isWon, isOver, results } = this.cup, last = results.at(-1);
    if (isWon) return "The Draft Cup is yours";
    if (isOver) return last[0] === last[1] ? "A draw ends the run" : "The run is over";
    return "Win all four, and the cup is yours";
  }

  teamHtml(team, i) {
    const { results, number, isOver } = this.cup, result = results[i - 1];
    const state = !i ? "<span></span>" : result ? `<span class="result ${result[0] > result[1] ? "won" : "lost"}">${result.join("–")}</span>` : i === number && !isOver ? '<span class="result">next</span>' : "<span></span>";
    return `<button class="opponent" data-do="team" data-team="${i}" aria-pressed="${i === this.looksAt}"><span class="number">${i || ""}</span>${crest(team.code, 44)}${shirtOf(team.code, i ? { hosts: this.cup.teams[0].code } : {})}
      <span class="who"><b>${esc(team.name)}</b><span>${team.captain ? `captain ${esc(team.captain.name)}` : ""}</span></span>${state}<span class="strength">${whole(team.strength())}</span></button>`;
  }
}
