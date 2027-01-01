/** A squad that is being picked: fifteen shirts, a bench, a captain, and for a competition the reserves. */

import { Problem, post } from "../core/api.js";
import { BENCH_SIZE, POSITIONS, average, fitAt } from "../core/rugby.js";

export class Squad {
  /** `travelling`: so many reserves go along, for a competition. */
  constructor({ name = "", code = null, travelling = 0 } = {}) {
    Object.assign(this, { name, code, travelling });
    this.clear();
  }

  clear() { Object.assign(this, { slots: {}, bench: [], reserves: [], captain: null }); }

  get everybody() { return [...POSITIONS.map(position => this.slots[position]).filter(Boolean), ...this.bench, ...this.reserves]; }
  get missing() { return POSITIONS.filter(position => !this.slots[position]); }
  get isFull() { return this.free === null; }

  /** The same person comes with another number from another season, so his name decides. */
  has(player) { return this.everybody.some(({ name }) => name === player.name); }

  // -- picking ------------------------------------------------------------------------------
  // A place is a position, or a number for a seat: 0 to 7 on the bench, from 8 on the reserves.

  /** The list a seat belongs to, and its number in it. */
  seat(place) { return place < BENCH_SIZE ? [this.bench, place] : [this.reserves, place - BENCH_SIZE]; }

  at(place) {
    if (typeof place !== "number") return this.slots[place];
    const [men, seat] = this.seat(place);
    return men[seat];
  }

  /** A place that can be filled now: nobody sits behind an empty seat. */
  nearest(place) {
    if (typeof place !== "number") return place;
    const [men, seat] = this.seat(place);
    return place - seat + Math.min(seat, men.length);
  }

  /** The first place that is still free, null if there is none. */
  get free() {
    if (this.missing.length) return this.missing[0];
    if (this.bench.length < BENCH_SIZE) return this.bench.length;
    return this.reserves.length < this.travelling ? BENCH_SIZE + this.reserves.length : null;
  }

  /** Whoever was in that place isn't in the squad any more, or changes places with somebody without a shirt. */
  pick(place, player) {
    const before = this.at(place), waited = [this.bench, this.reserves].find(men => men.includes(player));
    if (before && waited) waited[waited.indexOf(player)] = before;
    else this.drop(player);
    if (typeof place !== "number") this.slots[place] = player;
    else {
      const [men, seat] = this.seat(this.nearest(place));
      men[seat] = player;
    }
  }

  drop({ name }) {
    for (const position of POSITIONS) if (this.slots[position]?.name === name) delete this.slots[position];
    this.bench = this.bench.filter(player => player.name !== name);
    this.reserves = this.reserves.filter(player => player.name !== name);
    if (this.captain?.name === name) this.captain = null;
  }

  /** The best of these players for every shirt and seat that is still free. */
  async fillFrom(players) {
    const known = new Map([...players, ...this.everybody].map(player => [player.id, player]));
    const also = this.travelling ? { reserves: this.reserves.map(({ id }) => id) } : {};
    const { slots, bench, reserves, captain } = await post("/api/team/pick", { player_ids: players.map(({ id }) => id), ...this.ids(), ...also });
    this.slots = Object.fromEntries(Object.entries(slots).map(([position, id]) => [position, known.get(id)]));
    this.bench = bench.map(id => known.get(id));
    this.reserves = reserves.map(id => known.get(id));
    this.captain = known.get(captain) || null;
  }

  ids() {
    return {
      slots: Object.fromEntries(Object.entries(this.slots).map(([position, { id }]) => [position, id])),
      bench: this.bench.map(({ id }) => id), captain: this.captain?.id ?? null,
    };
  }

  /** The strength of some shirts, by their numbers, 0 to 100; null if nobody wears them yet. */
  strength(numbers = POSITIONS.map((_, i) => i + 1)) {
    const worn = numbers.map(number => POSITIONS[number - 1]).filter(position => this.slots[position]);
    return worn.length ? average(worn.map(position => fitAt(this.slots[position], position))) : null;
  }

  // -- for the server -------------------------------------------------------------------------

  /** Makes a team of it that can play. Returns its id. */
  async register(name = this.name) {
    if (!this.captain) await this.fillFrom([]);  // the one the others listen to
    const { team_id: id, problems } = await post("/api/team", { name, code: this.code, ...this.ids() });
    if (problems.length) throw new Problem(`${name}: ${problems.join(" ")}`);
    return id;
  }

  /** From the answer of an endpoint that knows a whole team with its `pool`. */
  static from({ name, code = null, pool, slots, bench, captain }) {
    const squad = new Squad({ name, code }), byId = new Map(pool.map(player => [player.id, player]));
    squad.slots = Object.fromEntries(Object.entries(slots).map(([position, id]) => [position, byId.get(id)]));
    squad.bench = bench.map(id => byId.get(id));
    squad.captain = byId.get(captain) || null;
    return squad;
  }
}
