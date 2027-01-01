/** What a manager is told about the other side. It goes by who is on the field, so it is asked again after every change. */

import { SIDES } from "../core/rugby.js";

export class Scouting {
  /** `changed()` is called when there is something new to show. */
  constructor(match, changed) { Object.assign(this, { match, changed, told: {}, known: "" }); }

  /** For the manager of `side`: see match_sessions/scouting.py. Nothing until the first answer is there. */
  of(side) {
    const { state } = this.match, onField = SIDES.map(one => state[one].lineup.filter(({ off }) => !off).map(({ id, position }) => id + position));
    const about = JSON.stringify([side, onField]);
    if (about !== this.known) this.ask(side, this.known = about);
    return this.told[side] || null;
  }

  async ask(side, about) {
    const answer = await this.match.scouting(side).catch(() => null);  // a match goes on without advice
    if (!answer || about !== this.known) return;
    this.told[side] = answer;
    this.changed();
  }
}
