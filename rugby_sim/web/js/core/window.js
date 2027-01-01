/** What opens on top of a screen instead of making it longer: decisions, details and messages. */

import { Problem } from "./api.js";
import { $, esc } from "./html.js";

let open = null;

/**
 * `html`: the insides. `does`: like a screen's. `mustDecide`: it can't be closed without an
 * answer. `size`: "wide" for tables. `closed`: called when it is closed without an answer.
 */
export function openWindow(html, { does = {}, mustDecide = false, size = "", closed, keys } = {}) {
  open = { does, mustDecide, closed, keys };
  const window = $("#window");
  window.innerHTML = `<div role="dialog" aria-modal="true" class="${size}">${html}</div>`;
  window.hidden = false;
  return window.firstElementChild;
}

export function closeWindow() {
  open = null;
  $("#window").hidden = true;
  $("#window").innerHTML = "";
}

export const showsWindow = () => open !== null;

const own = { "close-window": () => dismiss() };
export const windowDoes = name => open && (open.does[name] || own[name]);

function dismiss() {
  if (!open || open.mustDecide) return;
  const { closed } = open;
  closeWindow();
  closed?.();
}

/** A number key presses the button that shows it, Escape closes the window. */
export function startWindows() {
  $("#window").addEventListener("mousedown", event => { if (event.target.id === "window") dismiss(); });
  addEventListener("keydown", event => {
    if (!open) return;
    if (event.key === "Escape") dismiss();
    if (/^[1-9]$/.test(event.key) && !event.target.closest("input")) $(`#window [data-key="${event.key}"]`)?.click();
  });
}

export const windowHead = (title, about = "", closes = true, picture = "") => `
  <header class="window-head">${picture}<h2>${esc(title)}</h2>${about ? `<span>${about}</span>` : ""}
    ${closes ? '<button class="button" data-do="close-window">Close</button>' : ""}</header>`;

/** Asks before something that can't be taken back. `then` runs on yes. */
export function askFirst(question, yes, then) {
  openWindow(`<h2>${esc(question)}</h2><div class="choices two">
    <button data-do="yes" data-key="1"><kbd>1</kbd><b>${esc(yes)}</b></button>
    <button data-do="close-window" data-key="2"><kbd>2</kbd><b>Cancel</b></button></div>`,
  { does: { yes: () => { closeWindow(); then(); } } });
}

// -- words at the lower edge ------------------------------------------------------------

let fading;

/** A sentence that goes away by itself. */
export function tell(text, isProblem = false) {
  const message = $("#message");
  clearTimeout(fading);
  message.className = `message ${isProblem ? "problem" : ""}`;
  message.textContent = text;
  message.hidden = false;
  fading = setTimeout(() => message.hidden = true, 3500 + 35 * text.length);
}

export const tellProblem = error => tell(error.message, true);

/**
 * Covers the screen while the game is working on something that takes a moment. Returns what
 * `work` returns; if it goes wrong it says why and returns undefined.
 */
export async function working(text, work) {
  const cover = $("#working");
  cover.firstElementChild.textContent = text;
  const appears = setTimeout(() => cover.hidden = false, 150);  // no flicker for what is quick
  try {
    return await work();
  } catch (error) {
    tellProblem(error);
    if (!(error instanceof Problem)) console.error(error);
    return undefined;
  } finally {
    clearTimeout(appears);
    cover.hidden = true;
  }
}
