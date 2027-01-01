/**
 * What can be played. `open` shows a mode, `goOn(id, intoTheMatch)` goes back into one of its
 * saved games. A mode with matches that belong to nothing else has `goOnMatch(match, page)`;
 * `page` is what it gave that match when it began.
 */

import { classics } from "./classics/classics.js";
import { working } from "./core/window.js";
import { cup } from "./draft/cup.js";
import { draft } from "./draft/draft.js";
import { MatchClient } from "./match/client.js";
import { openSavedGames } from "./saved/saved_screen.js";
import { exhibition, friendly } from "./screens/friendly.js";
import { trophies } from "./screens/trophies.js";
import { season } from "./season/season.js";
import { tournament } from "./tournament/tournament.js";

export const MODES = {
  saved: { label: "Saved games", open: () => openSavedGames(goOn) },
  friendly: { label: "Friendly", ...friendly },
  draft: { label: "Draft", ...draft },
  cup: { label: "Draft Cup", ...cup },
  tournament: { label: "Tournament", ...tournament },
  season: { label: "Season", ...season },
  classics: { label: "Classic Matches", ...classics },
  trophies: { label: "Trophies", ...trophies },
  exhibition: { label: "Exhibition", ...exhibition },
};

/** `game`: see saved_games.js. Somebody who has left it during a match is in that match again. */
export async function goOn({ id, mode, page, match }) {
  if (mode !== "match") return MODES[mode].goOn(id, Boolean(match?.kicked_off));
  const client = await working("Getting your match", () => MatchClient.find(id));
  return client && MODES[page.mode].goOnMatch(client, page);
}
