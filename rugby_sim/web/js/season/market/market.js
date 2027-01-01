/** The transfer window of a club, as far as the page knows it. The server decides, see market.py. */

import { get, post } from "../../core/api.js";

export class Market {
  window = null;  // see market_json.py: the budget, the squad, the offers and the deals
  targets = [];  // everybody else
  hasChanged = false;  // since the season was asked for last

  /** `season`: its address. */
  constructor(season) { this.address = `${season}/market`; }

  async load() {
    const { targets, ...window } = await get(this.address);
    Object.assign(this, { window, targets });
    return this;
  }

  /** The answer to a deal. `left`: who doesn't belong to the squad any more and can be had by everybody. */
  take({ answer, left, renewed, ...window }) {
    const ours = new Set(window.squad.map(({ key }) => key));
    Object.assign(this, { window, hasChanged: true, targets: [...this.targets.filter(({ key }) => !ours.has(key)), ...(left ? [left] : [])] });
    return answer ?? renewed;
  }

  offer = async (key, salary, years) => this.take(await post(`${this.address}/offer`, { key, salary, years }));
  /** `deal`: "find_buyer", "sell", "refuse", "let_go" or "marquee". */
  deal = async (deal, key) => this.take(await post(`${this.address}/${deal}`, { key }));
  /** New contracts for everybody whose old one is over. How many have got one. */
  renewAll = async () => this.take(await post(`${this.address}/renew_all`));
  /** {id, asks: what he wants a year for one year, for two ...} */
  about = key => get(`${this.address}/${key}`);

  isOurs({ key }) { return this.window.squad.some(one => one.key === key); }
  find(key) { return [...this.window.squad, ...this.targets].find(one => one.key === key); }

  /** Of the salary cap, for him. Whoever stays gives back what he has earned so far. */
  roomFor(player) { return this.window.room + (this.isOurs(player) && player.years && !player.is_marquee ? player.salary : 0); }

  /** Why he can't come, whatever he earns. "" if he can. */
  whyNot(player) {
    const { quota, budget, kind, signed } = this.window;
    if (this.isOurs(player)) return kind === "summer" ? "" : "New contracts have to wait until the summer.";
    if (kind === "joker" && signed.length) return "You have signed the one player this window allows.";
    if (player.is_foreign && quota.have >= quota.limit) return `Your league allows ${quota.limit} foreign players, and you have ${quota.have}.`;
    return player.fee > budget ? "His club wants more than you have for transfers." : "";
  }
}
