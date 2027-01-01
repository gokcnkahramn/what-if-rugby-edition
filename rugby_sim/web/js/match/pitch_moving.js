/** The Spatial Engine knows where every player is: they are drawn there. */

import { numberOf } from "../core/rugby.js";
import { PitchView } from "./pitch_view.js";

const CARRIES_WITHIN_M = 2.5, A_JUMP_M = 12, NEWS_FOR_S = 7, UNDER_THE_SENTENCE_M = 50;

export class MovingPitch extends PitchView {
  show(state, events) {
    this.hideWhoIsOff(state);
    const { picture } = state;
    if (!picture) return this.standStill(state);
    const now = performance.now(), { ball } = picture;
    // Between two moments of a match, or after a stoppage, everybody is somewhere else.
    const cut = !this.last || this.placed !== this.root || Math.hypot(ball.x - this.last.ball.x, ball.y - this.last.ball.y) > A_JUMP_M;
    if (cut || this.last.second !== picture.second) {
      this.moveIn(cut ? 0 : Math.min(.4, (now - this.seen) / 1000));
      Object.assign(this, { last: picture, seen: now, placed: this.root });
      this.place(picture);
    }
    this.tell(state, events);
  }

  place({ ball, players }) {
    let nearest = null, least = CARRIES_WITHIN_M;
    for (const player of players) {
      const man = this.men[player.side + numberOf(player.position)];
      this.put(man, [player.x, player.y]);
      man.classList.toggle("up", player.jumping || player.celebrating);
      man.classList.toggle("celebrating", player.celebrating);
      man.classList.toggle("changing", player.changing);
      const away = Math.hypot(player.x - ball.x, player.y - ball.y);
      if (away < least) [nearest, least] = [player, away];
    }
    this.put(this.ball, [ball.x, ball.y]);
    this.root.classList.toggle("says-above", players.some(({ celebrating, y }) => celebrating && y > UNDER_THE_SENTENCE_M));
    const man = nearest && this.match.state[nearest.side].lineup.find(({ id }) => id === nearest.id);
    const carrier = man && this.find(man.name);
    this.point(carrier?.who, carrier?.name);
  }

  /** The last line of the commentary while it is news, then what is going on. */
  tell(state, events) {
    const line = events.at(-1), { picture } = state;
    if (line !== this.line) Object.assign(this, { line, heard: picture.second });
    if (line && picture.second - this.heard < NEWS_FOR_S * state.speed) {
      return this.say(line.minute, line.team && this.match.sideOf(line.team), line.text, ["try", "goal"].includes(line.moment));
    }
    const { possession } = picture;
    return this.say(state.minute, possession, picture.stoppage || (possession ? `${state[possession].name} in possession` : "Loose ball"));
  }

  standStill(state) { this.say(state.minute, "", "The teams come out."); }
}
