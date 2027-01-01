/** A penalty for a side you manage: what to do with it is asked in a window over the pitch. */

import { esc } from "../core/html.js";
import { closeWindow, openWindow, showsWindow } from "../core/window.js";
import { ordinal } from "../core/rugby.js";

const CHOICES = {
  posts: ["Kick at goal", "Three points if it goes over"],
  touch: ["Kick to touch", "Line-out close to their line"],
  scrum: ["Scrum", "Your pack against theirs"],
  quick_tap: ["Quick tap", "Before they are back in line"],
};
const ORDER = ["posts", "touch", "scrum", "quick_tap"];

/** Opens the window if a decision is waiting and isn't being asked for already. */
export function askForDecision(match) {
  const { pending_penalty: penalty } = match.state;
  if (!penalty || showsWindow()) return;
  const choices = ORDER.filter(choice => penalty.choices.includes(choice));
  openWindow(`<h2>Penalty to ${esc(match.state[penalty.side].name)}</h2><p>${situation(match, penalty)}</p>
    <div class="choices">${choices.map((choice, i) => `<button data-do="decide" data-key="${i + 1}" data-choice="${choice}"><kbd>${i + 1}</kbd>
      <b>${CHOICES[choice][0]}</b><small>${esc(detail(match, penalty.side, choice))}</small></button>`).join("")}</div>`, {
    mustDecide: true,
    does: { decide: ({ choice }) => { closeWindow(); match.do("penalty", { choice }); } },
  });
}

function situation(match, { side, where }) {
  const { score, minute } = match.state, lead = side === "home" ? score.home - score.away : score.away - score.home;
  const standing = lead > 0 ? "You lead" : lead < 0 ? "You are behind" : "It is level at";
  return `${ordinal(minute)} minute, ${where[0].toLowerCase()}${where.slice(1)}. ${standing} ${score.home}–${score.away}. ${esc(match.events.at(-1)?.text || "")}`;
}

/** What has happened so far says something about the choice. */
function detail(match, side, choice) {
  const own = match.state.stats[side], goals = match.goals[side];
  if (choice === "posts" && goals.tried) return `Three points, ${goals.made} of ${goals.tried} went over so far`;
  if (choice === "scrum" && own.scrums_contested) return `Your pack kept ${own.scrums_won} of its ${own.scrums_contested} so far`;
  if (choice === "touch" && own.lineouts_contested) return `Line-out near their line, ${own.lineouts_won} of ${own.lineouts_contested} won so far`;
  return CHOICES[choice][1];
}
