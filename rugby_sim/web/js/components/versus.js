/** The numbers of two teams, side by side. */

/** `rows`: [[label, home, away, unit or what is written instead: [home, away]], ...]. */
export const versus = rows => `<div class="versus">${rows.map(([label, home, away, unit = ""]) => {
  const most = Math.max(home, away) || 1, [first, second] = Array.isArray(unit) ? unit : [home + unit, away + unit];
  return `<div><b class="first">${first}</b><i class="home" style="--value:${100 * home / most}%"></i><span>${label}</span>
    <i class="away" style="--value:${100 * away / most}%"></i><b class="second">${second}</b></div>`;
}).join("")}</div>`;

const MATCH_ROWS = [
  ["Possession", "possession_pct", "%"], ["Territory", "territory_pct", "%"], ["Metres", "metres_gained"], ["Carries", "carries"],
  ["Passes", "passes"], ["Defenders beaten", "defenders_beaten"], ["Tackles", "tackles_made"], ["Tackles missed", "tackles_missed"],
  ["Turnovers won", "turnovers_won"], ["Rucks won", "rucks_won"], ["Penalties conceded", "penalties_conceded"], ["Handling errors", "handling_errors"],
  ["Scrums won", "scrum_success_rate", "%"], ["Line-outs won", "lineout_success_rate", "%"],
  ["Kicks from hand", "kicks_attempted"], ["In their 22", "red_zone_possessions"],
];
const SHARES = ["possession_pct", "territory_pct"];  // both together are 100

/** The box score of a match. `stats`: {home, away}, `goals`: {home, away} from kicksAtGoal. */
export function boxScore({ home, away }, goals) {
  const share = ({ made, tried }) => tried ? 100 * made / tried : 0, words = ({ made, tried }) => `${made}/${tried}`;
  return versus([...MATCH_ROWS.map(([label, key, unit]) => {
    const first = Math.round(home[key] ?? 0);
    return [label, first, SHARES.includes(key) ? 100 - first : Math.round(away[key] ?? 0), unit];
  }), ["Kicks at goal", share(goals.home), share(goals.away), [words(goals.home), words(goals.away)]]]);
}
