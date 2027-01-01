/** Starts the game: the pictures, the menu and the first screen. */

import { openProfile } from "./components/about.js";
import { icon } from "./core/icons.js";
import { loadPictures } from "./core/pictures.js";
import { drawFrame, startShell } from "./core/shell.js";
import { soundIsOn, switchSound } from "./core/sound.js";
import { startWindows, working } from "./core/window.js";
import { MODES } from "./modes.js";
import { openStart } from "./screens/start.js";

const soundButton = () =>
  `<button class="rail-end" data-do="sound" aria-pressed="${soundIsOn()}">${icon(soundIsOn() ? "sound" : "silent")}<span>${soundIsOn() ? "Sound" : "Silent"}</span></button>`;

startWindows();
startShell({
  entries: [["home", "Home"], ...Object.entries(MODES).map(([mode, { label }]) => [mode, label])],
  open: mode => mode === "home" ? openStart() : MODES[mode].open(),
  does: { sound: () => { switchSound(); drawFrame(); }, about: ({ player }) => openProfile(+player) },
  atTheEndOfTheMenu: soundButton,
});
await working("Getting the pictures", loadPictures);
openStart();
