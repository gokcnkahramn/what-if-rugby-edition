/** One out of a few, all of them in sight. */

import { esc } from "../core/html.js";

/**
 * `options`: [[value, label, why not, mark, title], ...], a mark is HTML after the label. A click
 * calls the screen's `does[name]` with data.value.
 */
export const segments = (name, options, chosen) => `
  <div class="segments" role="group">${options.map(([value, label, off, mark = "", title = ""]) =>
    `<button data-do="${name}" data-value="${esc(value)}" aria-pressed="${String(value) === String(chosen)}" ${off || title ? `title="${esc(off || title)}"` : ""} ${off ? "disabled" : ""}>${esc(label)}${mark}</button>`).join("")}</div>`;

/** The small tabs in the head of a panel. */
export const smallTabs = (name, options, chosen) => `
  <span class="small-tabs">${options.map(([value, label]) =>
    `<button data-do="${name}" data-value="${esc(value)}" aria-selected="${value === chosen}">${esc(label)}</button>`).join("")}</span>`;
