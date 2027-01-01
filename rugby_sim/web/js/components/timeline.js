/** A match on one line: who led by how much, and when something happened. */

import { esc } from "../core/html.js";

const FULL_TIME = 80, MOST = 28;  // a lead of so many points fills the whole height
const SHOWN = { try: "Try", goal: "Kick over", missed: "Kick missed", yellow_card: "Yellow card", red_card: "Red card" };

/** `events`: the commentary. `now`: how far the match has got. `codes`: {home, away} for the ends. */
export function timeline(events, now, codes, sideOf) {
  const length = Math.max(FULL_TIME, now, events.at(-1)?.minute || 0);
  const place = minute => 100 * minute / length;
  const moments = events.map((event, index) => SHOWN[event.moment] && marker(event, index, sideOf(event.team), place(event.minute)));
  return `
    <div class="ends"><span class="home"><i></i>${esc(codes.home)}</span><span class="away"><i></i>${esc(codes.away)}</span></div>
    <div class="plot">
      <svg viewBox="0 0 ${length} 100" preserveAspectRatio="none">
        <defs><clipPath id="up"><rect width="${length}" height="50"/></clipPath><clipPath id="down"><rect y="50" width="${length}" height="50"/></clipPath></defs>
        <g opacity=".5"><path d="${leadPath(events, now)}" fill="var(--home)" clip-path="url(#up)"/><path d="${leadPath(events, now)}" fill="var(--away)" clip-path="url(#down)"/></g>
        <path d="M0 50H${length}M40 4V96M20 44V56M60 44V56${length > FULL_TIME ? "M80 4V96" : ""}" stroke="var(--line-strong)" vector-effect="non-scaling-stroke"/></svg>
      ${moments.filter(Boolean).join("")}<span class="now" style="left:${place(now)}%"></span></div>`;
}

/** The home side's lead as an area, upwards; the away side's downwards. */
function leadPath(events, now) {
  const height = lead => 50 - 44 * Math.max(-1, Math.min(1, lead / MOST));
  let path = "M0 50", lead = 0;
  for (const event of events) {
    const next = event.score_home - event.score_away;
    if (next !== lead) path += `H${event.minute}V${height(next)}`;
    lead = next;
  }
  return `${path}H${now}V50Z`;
}

const marker = (event, index, side, left) => `
  <button class="moment ${side} ${event.moment}" data-do="show-line" data-line="${index}" style="left:${left}%;top:${side === "away" ? 80 : 20}%"
    title="${Math.max(1, event.minute)}' ${SHOWN[event.moment]}, ${esc(event.player || event.team)} (${event.score_home}-${event.score_away})"><i></i></button>`;
