/** Browsing sideways, round and round: after the last one the first one comes again. */

import { turnWithTheWheel } from "./pages.js";

export const around = (index, count) => ((index % count) + count) % count;

/** What is in sight when `at` is in the middle: [[item, its index, how far from the middle], ...]. */
export const inSight = (items, at, reach) => Array.from({ length: 2 * reach + 1 }, (_, i) => {
  const index = around(at + i - reach, items.length);
  return [items[index], index, i - reach];
});

const DRAG_PX = 60;  // less is a click

/** The wheel and dragging over `element` call step(1) or step(-1), dragging far also more. */
export function browse(element, step, cardPx = 260) {
  turnWithTheWheel(element, step);
  let from = null;
  element.addEventListener("pointerdown", ({ clientX }) => { from = clientX; });
  element.addEventListener("click", event => {
    const moved = from === null ? 0 : event.clientX - from;
    from = null;
    if (Math.abs(moved) < DRAG_PX) return;
    event.stopPropagation();  // it wasn't meant for the card under the pointer
    step(-Math.sign(moved) * Math.max(1, Math.round(Math.abs(moved) / cardPx)));
  }, true);
}
