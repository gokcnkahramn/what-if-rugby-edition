/**
 * The frame around every screen: the menu on the left, the bar on top with the one button
 * that moves the game on, the tabs, and the stage below them that never scrolls.
 *
 * A screen is an object. Only `id` and `draw` have to be there:
 *   id       the id of its <section>, for the style sheet
 *   draw     (root) => draws it, also after a change of the window's size
 *   mode     which entry of the menu is lit
 *   title    () => ({picture, name, about}) in the bar
 *   middle   () => HTML in the middle of the bar, the score for example
 *   aside    () => HTML in the bar, left of the button
 *   go       () => ({label, icon, does, off}) the button; `off` says why it can't be pressed yet
 *   tabs     () => [[key, label, off], ...], with `tab` the one that is open and `openTab(key)`
 *   hint     () => a sentence at the right end of the tabs
 *   does     what its data-do, data-change and data-input names do, see core/html.js
 *   step     (1 or -1) => the arrow keys, for what is browsed sideways
 *   leave    () => called when another screen takes its place
 */

import { $, esc, listen } from "./html.js";
import { icon } from "./icons.js";
import { showsWindow, windowDoes } from "./window.js";

let current = { id: "nothing", draw() {} };
let menu = [];
let openMode = () => {};
const extras = { does: {}, atTheEndOfTheMenu: () => "" };

/** `entries`: [[mode, label], ...]. `open(mode)` shows that mode. */
export function startShell({ entries, open, does, atTheEndOfTheMenu }) {
  menu = entries;
  openMode = open;
  Object.assign(extras, { does, atTheEndOfTheMenu });
  listen(document, new Proxy({}, { get: (_, name) => actionOf(name) }));
  addEventListener("keydown", pressContinueWithSpace);
  addEventListener("keydown", stepWithTheArrows);
  let waiting;
  addEventListener("resize", () => { clearTimeout(waiting); waiting = setTimeout(drawAgain, 120); });
}

const own = {
  "open-mode": ({ mode }) => openMode(mode),
  "open-tab": ({ tab }) => current.openTab?.(tab),
  go: () => { const go = current.go?.(); if (go && !go.off) go.does(); },
};

/** What is open on top of the screen comes first. */
const actionOf = name => windowDoes(name) || current.does?.[name] || extras.does[name] || own[name];

export function show(screen) {
  if (screen !== current) current.leave?.();
  current = screen;
  const stage = document.createElement("section");
  stage.className = "screen";
  stage.id = screen.id;
  $("#stage > .screen").replaceWith(stage);
  document.body.classList.toggle("at-start", screen.id === "start");
  drawFrame();
  screen.draw(stage);
}

export const isShown = screen => current === screen;

/** Everything of the screen that is open, once more. */
export function drawAgain() {
  drawFrame();
  current.draw($("#stage > .screen"));
}

/** The bar, the tabs and the menu. */
export function drawFrame() {
  drawBar();
  drawTabs();
  $("#menu").innerHTML = menu.map(([mode, label]) =>
    `<button data-do="open-mode" data-mode="${mode}" ${mode === current.mode ? 'aria-current="page"' : ""}>${icon(mode)}<span>${label}</span></button>`,
  ).join("") + extras.atTheEndOfTheMenu();
}

export function drawBar() {
  const title = current.title?.() || {}, go = current.go?.();
  $("#title").innerHTML = `${title.picture || ""}<b>${esc(title.name || "What If Rugby Edition")}</b>${title.about ? `<span>${esc(title.about)}</span>` : ""}`;
  $("#middle").innerHTML = current.middle?.() || "";
  $("#aside").innerHTML = current.aside?.() || "";
  const button = $("#continue");
  button.hidden = !go;
  if (!go) return;
  button.disabled = Boolean(go.off);
  button.title = go.off || "Space bar";
  button.innerHTML = `<span>${esc(go.label)}</span><span aria-hidden="true">${go.icon || "▶"}</span>`;
}

export function drawTabs() {
  const tabs = current.tabs?.() || [], hint = current.go?.()?.off || current.hint?.() || "";
  const row = $("#tabs");
  row.hidden = !tabs.length && !hint;
  row.innerHTML = tabs.map(([key, label, off]) =>
    `<button role="tab" data-do="open-tab" data-tab="${key}" aria-selected="${key === current.tab}" ${off ? "disabled" : ""}>${esc(label)}</button>`).join("")
    + `<span class="hint">${hint}</span>`;
}

function pressContinueWithSpace(event) {
  if (event.code !== "Space" || showsWindow() || event.target.closest("input, select, textarea, button")) return;
  event.preventDefault();
  $("#continue").click();
}

function stepWithTheArrows({ key, target }) {
  const by = { ArrowRight: 1, ArrowLeft: -1 }[key];
  if (by && !showsWindow() && !target.closest("input, select, textarea")) current.step?.(by);
}
