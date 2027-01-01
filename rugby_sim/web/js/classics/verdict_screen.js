/** How it went compared with the real match: a star for every objective. */

import { esc } from "../core/html.js";
import { competitionLogo, crest } from "../core/pictures.js";
import { drawAgain } from "../core/shell.js";
import { star, stars } from "./stars.js";

export class VerdictScreen {
  id = "verdict";

  /** `verdict`: the answer of the server. `score`: [home, away] of this time. `more()`, `again()`. */
  constructor({ frame, match, logo, score, more, again }) {
    Object.assign(this, frame, { match, logo, score, more, verdict: null });
    this.does = { ...frame.does, again };
  }

  /** The server has counted the stars. */
  says(verdict) { this.verdict = verdict; drawAgain(); }

  title() { return { picture: competitionLogo(this.logo, 32), name: "The verdict", about: this.match.display_name }; }
  aside() { return '<button class="button" data-do="again">Play it again</button>'; }
  go() { return { label: "More matches", does: this.more }; }

  draw(root) {
    const { match, verdict, score } = this;
    if (!verdict) { root.innerHTML = ""; return; }
    const { stars: earned, star_cap: most, best_stars: best, objectives_passed: passed, objectives_failed: failed } = verdict;
    const line = done => ({ description }) => `<p class="${done ? "done" : ""}">${star(done)}<span>${esc(description)}</span></p>`;
    root.innerHTML = `<div class="panel">
      <div class="counted">${stars(earned, most)}<p>${earned === most ? "Every star there is." : best > earned ? `Your best is still ${best} of ${most}.` : `${earned} of ${most} stars.`}</p></div>
      <div class="then-and-now"><div><span class="muted">This time</span><b>${crest(match.home_code, 44)}<span>${score.join("–")}</span>${crest(match.away_code, 44)}</b></div>
        <div><span class="muted">In ${match.year}</span><b>${esc(match.real_score)}</b></div></div>
      <div class="objectives">${passed.map(line(true)).join("")}${failed.map(line(false)).join("")}</div></div>`;
  }
}
