/** Who has changed his club this season, and who has stayed with a new contract. */

import { esc } from "../core/html.js";
import { byColumns } from "../components/columns.js";
import { tableIn } from "../components/pages.js";
import { panel } from "../competition/hub.js";
import { teamHtml } from "../competition/tables.js";
import { brief } from "./money.js";

const N = "number right", ALL = "minmax(0, 1fr)";
const from = ({ from_club: club, to_club: to }) => club === to ? '<span class="muted">new contract</span>' : club ? teamHtml(club) : '<span class="muted">had no club</span>';
const to = ({ to_club: club }) => club ? teamHtml(club) : '<span class="muted">without a club</span>';

/** `rows`: see transfer_line in market.py. */
export const transfersTable = (rows, myTeam, options = {}) => byColumns([
  ["Player", ALL, row => `<b>${esc(row.player_name)}</b>`, "team"], ["From", ALL, from, "team"], ["To", ALL, to, "team"],
  ["Salary", "54px", ({ salary }) => salary ? brief(salary) : "", N], ["Years", "38px", ({ years, to_club: club }) => club && years || "", N], ["Fee", "54px", ({ fee }) => fee ? brief(fee) : "", N],
], { rows, widest: 760, most: 30, classes: row => [row.from_club, row.to_club].includes(myTeam) ? "mine" : "", empty: "Nobody has changed his club.", ...options });

export function drawTransfers(root, hub) {
  const { state: { transfers }, myTeam } = hub.running;
  root.innerHTML = panel("all-transfers", "Transfers", hub.whoseHtml());
  tableIn(root, "#all-transfers", transfersTable([...hub.only(transfers, row => [row.from_club, row.to_club].includes(myTeam))].reverse(), myTeam));
}
