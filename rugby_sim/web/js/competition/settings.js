/** How a competition is played: with which squad, on which engine. The same choice for tournaments and seasons. */

import { esc } from "../core/html.js";
import { drawAgain } from "../core/shell.js";
import { segments } from "../components/choice.js";

const SQUAD = ["squad", "Your squad", [["yours", "The 23 you pick"], ["everybody", "Everybody"]], { yours: "Nobody else can play", everybody: "The best 23 who are fit, before every match" }];
const ENGINE = ["engine", "Engine for your matches", [["old", "Old Engine"], ["spatial", "Spatial Engine"]], { old: "Phase by phase", spatial: "Player by player" }];

/** `extra`: more of the same kind: [setting, label, options, what the chosen one means]. */
export function settingsHtml(plan, { ownTeam = true, extra = [] } = {}) {
  const choice = ([setting, label, options, means]) => `<div class="choice"><span><b>${label}</b><small>${means[plan[setting]]}</small></span>${segments(`set-${setting}`, options, plan[setting])}</div>`;
  return `<div class="panel settings"><header><b>How you play it</b></header><div class="body">
    ${[...(ownTeam ? [SQUAD, ENGINE] : []), ...extra].map(choice).join("")}
    <label class="choice"><span><b>Number</b><small>The same number gives the same results again</small></span>
      <input class="pick" data-input="seed" inputmode="numeric" placeholder="Any" value="${esc(plan.seed)}"></label></div></div>`;
}

export const settingsActions = (plan, extra = []) => ({
  seed: value => { plan.seed = value; },
  ...Object.fromEntries(["squad", "engine", "fixture_mode", ...extra].map(setting => [`set-${setting}`, ({ value }) => { plan[setting] = value; drawAgain(); }])),
});

/** What the server gets of it. */
export const seedOf = ({ seed }) => parseInt(seed, 10) || null;
