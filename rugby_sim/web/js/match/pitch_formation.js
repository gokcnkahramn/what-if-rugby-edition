/** The Old Engine knows what happens and roughly where: the teams stand as they would then. */

import { NOT_PLAY } from "./event_kinds.js";
import { formationFor, kickOff } from "./formations.js";
import { PitchView } from "./pitch_view.js";

const WALK_S = .9, FLIGHT_AFTER_MS = 750;
const ENDS = { forward_heavy: 1, backs_heavy: -1, blitz: 1, drift: -1, kick_heavy: 1, ball_in_hand: -1 };

/** What a side means to do, each axis from -1 to 1: as its manager has chosen, or by itself. */
const planOf = ({ tactics, by_itself }) => Object.fromEntries(Object.entries(by_itself).map(([axis, choice]) => [axis, ENDS[tactics[axis] || choice] || 0]));

export class FormationPitch extends PitchView {
  show(state, events) {
    this.hideWhoIsOff(state);
    const line = events.at(-1);
    if (line) this.say(line.minute, line.team && this.match.sideOf(line.team), line.text, ["try", "goal"].includes(line.moment));
    const play = events.findLast(({ kind }) => !NOT_PLAY.includes(kind));
    const plans = { home: planOf(state.home), away: planOf(state.away) }, meant = JSON.stringify(plans);
    if (play === this.shown && meant === this.meant && this.placed === this.root) return;
    this.moveIn(this.placed === this.root ? WALK_S / state.speed : 0);
    Object.assign(this, { shown: play, meant, placed: this.root });
    this.stand(play ? formationFor(play, this.match.sideOf(play.team), plans) : kickOff("home"), state.speed);
    const hero = play?.player && this.find(play.player);
    this.point(hero?.who, hero?.name);
  }

  stand({ home, away, ball, flies }, speed) {
    for (const [side, men] of Object.entries({ home, away })) {
      for (const [number, place] of Object.entries(men)) this.put(this.men[side + number], place);
    }
    this.put(this.ball, ball);
    clearTimeout(this.flight);
    if (flies) this.flight = setTimeout(() => this.put(this.ball, flies), FLIGHT_AFTER_MS / speed);
  }
}
