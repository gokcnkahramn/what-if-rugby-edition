/** Every game somebody can go on with, and the ones that are over. */

import { drawAgain, show } from "../core/shell.js";
import { showStadium } from "../core/pictures.js";
import { askFirst, working } from "../core/window.js";
import { deleteGame, drawSavedGames, savedGames } from "./saved_games.js";

class SavedScreen {
  id = "saved-games";
  mode = "saved";
  tab = "open";

  /** `goOn(game)`: see modes.js. */
  constructor(games, goOn) {
    this.games = games;
    const find = id => this.games.find(game => game.id === id);
    this.does = {
      "go-on": ({ id }) => goOn(find(id)),
      delete: ({ id }) => askFirst(`Delete "${find(id).title}"?`, "Delete it", async () => {
        await working("One moment", () => deleteGame(id));
        this.games = await savedGames();
        drawAgain();
      }),
    };
  }

  /** Of the tab that is open, or of `tab`. */
  shown(tab = this.tab) { return this.games.filter(({ finished }) => Boolean(finished) === (tab === "over")); }

  title() { return { name: "Saved games", about: "every mode saves by itself" }; }
  tabs() { return [["open", `To go on with (${this.shown("open").length})`], ["over", `Over (${this.shown("over").length})`]]; }
  openTab(tab) { this.tab = tab; drawAgain(); }

  draw(root) {
    const games = this.shown(), isOver = this.tab === "over";
    if (!this.drawn) showStadium();
    this.drawn = true;
    if (games.length) return drawSavedGames(root, isOver ? "Over" : "To go on with", isOver ? "have another look at the tables and the matches" : "a match goes on in the minute you have left it", games);
    root.innerHTML = `<div class="panel saved-games"><p class="empty">${isOver ? "No season and no tournament has come to its end yet." : "Nothing is going on. Whatever you begin is saved here by itself."}</p></div>`;
  }
}

export async function openSavedGames(goOn) {
  const games = await working("Getting your games", () => savedGames());
  if (games) show(new SavedScreen(games, goOn));
}
