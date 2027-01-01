/** Who comes on for whom, and when: decided in good time, before a match and during it. */

import { esc, optionsHtml } from "../core/html.js";
import { CAN_PLAY_THERE, fitAt, numberOf, sheetNames } from "../core/rugby.js";
import { shirt } from "../components/player_parts.js";

const MINUTES = [30, 35, 40, 45, 50, 55, 60, 65, 70, 75], USUAL = 55;

/** Of one side of a match as it is now. */
export function planHtml({ lineup, bench, plan }) {
  const names = sheetNames([...lineup, ...bench]);
  const row = man => {
    const change = plan.find(({ player }) => player === man.id), data = `data-player="${man.id}"`;
    const jobs = lineup.filter(({ off, position }) => !off && fitAt(man, position) >= CAN_PLAY_THERE).sort((one, other) => fitAt(man, other.position) - fitAt(man, one.position));
    const minutes = [...new Set([...MINUTES, change?.minute ?? USUAL])].sort((one, other) => one - other);
    return `<div>${shirt(man.shirt)}<span class="name" title="${esc(man.name)}">${esc(names[man.name])}</span>
      <select class="pick" data-change="plan-job" ${data} aria-label="${esc(man.name)} comes on for">${optionsHtml([["", "–"], ...jobs.map(({ position, name }) => [position, `${numberOf(position)} ${names[name]}`])], change?.position || "")}</select>
      <select class="pick" data-change="plan-minute" ${data} aria-label="in which minute" ${change ? "" : "disabled"}>${optionsHtml(minutes.map(minute => [minute, `${minute}'`]), change?.minute ?? USUAL)}</select></div>`;
  };
  return `<div class="players plan waits"><div class="head"><span></span><span>Comes on</span><span>For</span><span>Minute</span></div>${bench.map(row).join("")}</div>
    <footer class="plan-end"><button class="button small" data-do="plan-for-me">Let the assistant plan</button><button class="button small" data-do="plan-nothing" ${plan.length ? "" : "disabled"}>Clear</button></footer>`;
}

/** The actions that go with it. `team()`: the side as it is now, `send(changes)`: tells the match. */
export function planActions(team, send) {
  const planned = id => team().plan.find(({ player }) => player === id);
  // Nobody comes on twice, and nobody is replaced twice: the later choice counts.
  const plan = (player, position, minute) => send([
    ...team().plan.filter(change => change.player !== player && change.position !== position),
    ...(position ? [{ player, position, minute }] : []),
  ].map(({ player: player_id, ...change }) => ({ player_id, ...change })));
  return {
    "plan-job": (position, { dataset: { player } }) => plan(+player, position, planned(+player)?.minute ?? USUAL),
    "plan-minute": (minute, { dataset: { player } }) => plan(+player, planned(+player).position, +minute),
    "plan-for-me": () => send("assistant"),
    "plan-nothing": () => send([]),
  };
}
