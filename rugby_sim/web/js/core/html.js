/** Small helpers for the page itself. */

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

/** Any text that comes from outside, made safe for HTML. */
export const esc = text => String(text ?? "").replace(/[&<>"']/g, character => ESCAPES[character]);

/**
 * One set of listeners for a whole screen, however often its insides are drawn again.
 * A click on something with data-do="pick" calls does.pick(its data, the element).
 * A choice in a <select> or a file box with data-change="year", and every key typed in a
 * field with data-input="name", call does.year(its value, the element) in the same way.
 */
export function listen(root, does) {
  root.addEventListener("click", event => {
    const element = event.target.closest("[data-do]");
    if (!element || element.disabled || element.getAttribute("aria-disabled") === "true") return;
    does[element.dataset.do]?.(element.dataset, element);
  });
  for (const [happens, name] of [["change", "change"], ["input", "input"]]) {
    root.addEventListener(happens, event => {
      const field = event.target.closest(`[data-${name}]`);
      if (field) does[field.dataset[name]]?.(field.value, field);
    });
  }
}

/** The options of a <select>. `options`: [[value, label], ...]. */
export const optionsHtml = (options, chosen) => options.map(([value, label]) =>
  `<option value="${esc(value)}" ${String(value) === String(chosen) ? "selected" : ""}>${esc(label)}</option>`).join("");

export const plural = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;
