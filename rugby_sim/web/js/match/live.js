/** The match while it is played: the pitch, your team left of it, the commentary right of it. */

import { $, esc } from "../core/html.js";
import { cheer } from "../core/sound.js";
import { drawBar, drawTabs } from "../core/shell.js";
import { closeWindow } from "../core/window.js";
import { segments } from "../components/choice.js";
import { boardStyle } from "../components/pitch.js";
import { timeline } from "../components/timeline.js";
import { clockText } from "./clock.js";
import { askForDecision } from "./decisions.js";
import { FormationPitch } from "./pitch_formation.js";
import { MovingPitch } from "./pitch_moving.js";
import { SidePanel } from "./side_panel.js";
import { TeamPanel } from "./team_panel.js";

const PITCHES = { old: FormationPitch, spatial: MovingPitch };
const SPEEDS = [[1, "1x"], [2, "2x"], [4, "4x"], [8, "8x"]];
const VIEWS = [["full", "Full match"], ["moments", "Key moments"]];
const SCORES = ["try", "goal"];

export class LiveScreen {
  id = "match";

  constructor(day) {
    Object.assign(this, day.frame("match"));
    this.day = day;
    this.match = day.match;
    this.pitch = new PITCHES[this.match.state.engine](this.match);
    this.team = new TeamPanel(this.match, () => this.drawParts());
    this.words = new SidePanel(this.match);
    this.does = {
      ...this.team.does, ...this.words.does,
      speed: ({ value }) => this.match.do("speed", { speed: +value }),
      view: ({ value }) => this.match.do("view", { view: value }),
      "next-moment": () => this.match.do("next_moment"),
      "full-time": () => this.match.do("full_time"),
      "show-line": ({ line }) => this.words.showLine(+line),
    };
  }

  // -- the bar ------------------------------------------------------------------------------

  title() { return this.day.title(this.day.occasion.stage || "The match"); }

  middle() {
    const { score, home, away } = this.match.state;
    const cards = ({ lineup }) => `<span class="cards">${lineup.filter(man => man.card).map(man => `<i class="${man.card}"></i>`).join("")}</span>`;
    return this.day.scoreboard(`<span class="points"><span>${score.home}</span><span class="clock">${clockText(this.match.state)}</span><span>${score.away}</span></span>`,
      { home: cards(home), away: cards(away) });
  }

  go() {
    const { finished, simulating, pending_penalty } = this.match.state;
    if (finished) return { label: "Report", does: () => this.day.showReport() };
    if (simulating) return { label: "Full time", off: "The rest of the match is being played." };
    if (pending_penalty) return { label: "Play on", off: "First decide what to do with the penalty." };
    return this.match.plays ? { label: "Pause", icon: "❙❙", does: () => this.match.do("pause") } : { label: "Play on", does: () => this.match.do("resume") };
  }

  hint() {
    const { managed_sides, attention, finished } = this.match.state;
    if (finished) return "";
    if (attention) return `<b>${esc(whyItStopped(attention))}</b>`;
    return managed_sides.length ? "You make the changes: click a player, then somebody on the bench. “To full time” leaves them to your assistant." : "Both sides have a manager of their own.";
  }

  // -- the stage --------------------------------------------------------------------------

  draw(root) {
    root.innerHTML = `
      <div class="panel my-team" id="my-team"></div>
      <div class="middle">
        <div class="pitch whole ${this.match.state.engine}" id="field" style="${boardStyle(this.day.occasion.competition)}"></div>
        <div class="timeline" id="timeline"></div>
        <div class="controls" id="controls"></div>
      </div>
      <div class="right-column" id="words"></div>`;
    this.controls = null;  // they are drawn once and then only when something about them changes
    this.pitch.draw($("#field", root));
    this.team.root = $("#my-team", root);
    this.words.draw($("#words", root));
    this.drawParts();
    this.match.watch(news => this.goesOn(news));
    askForDecision(this.match);
  }

  leave() {
    this.match.stopWatching();
    closeWindow();
  }

  goesOn(news) {
    const { home_advantage_for: athome, finished } = this.match.state;
    const heard = news.some(({ moment, team }) => SCORES.includes(moment) && (!athome || team === athome));
    if (heard && !this.match.state.simulating) cheer();
    this.drawParts(news.length > 0);
    askForDecision(this.match);
    if (finished && !this.wasFinished) this.day.report = null;
    this.wasFinished = finished;
  }

  drawParts(somethingWasSaid = true) {
    const { state, events } = this.match;
    drawBar();
    drawTabs();
    this.pitch.show(state, events);
    this.team.draw();
    this.drawControls();
    if (!somethingWasSaid && !state.finished) return;
    this.words.show();
    $("#timeline").innerHTML = timeline(events, state.minute, { home: state.home.short_code, away: state.away.short_code }, name => this.match.sideOf(name));
  }

  drawControls() {
    const { speed, view, finished, simulating } = this.match.state, over = finished || simulating ? "disabled" : "";
    const html = `<div><span class="muted">Speed</span>${segments("speed", SPEEDS, speed)}</div><div>${segments("view", VIEWS, view)}</div>
      <div><button class="button" data-do="next-moment" ${over}>Next moment</button>
        <button class="button" data-do="full-time" title="Your assistant makes the changes from here" ${over}>To full time</button></div>`;
    if (html !== this.controls) $("#controls").innerHTML = html;
    this.controls = html;
  }
}

function whyItStopped({ kind, player }) {
  const reasons = { injury: `${player} is injured.`, red_card: `${player} is sent off.`, half_time: "Half-time." };
  return `${reasons[kind] || "The match waits."} Make your changes, then play on.`;
}
