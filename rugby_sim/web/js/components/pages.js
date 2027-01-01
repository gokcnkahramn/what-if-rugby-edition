/** Long lists are read page by page: the mouse wheel and two buttons turn them. */

import { $ } from "../core/html.js";

/** The rows of one page. `page` may be too high after the list has become shorter. */
export function onPage(rows, page, perPage) {
  const pages = Math.max(1, Math.ceil(rows.length / perPage)), at = Math.min(Math.max(page, 0), pages - 1);
  return { rows: rows.slice(at * perPage, (at + 1) * perPage), page: at, pages };
}

/** Nothing if one page is enough. The buttons call the screen's `does[name]` with data.page. */
export function pager(name, page, pages) {
  if (pages < 2) return "";
  const places = pages <= 12 ? Array.from({ length: pages }, (_, i) => `<i class="${i === page ? "on" : ""}"></i>`).join("")
    : `<span class="number">${page + 1} of ${pages}</span>`;
  return `<div class="pager"><button class="button" data-do="${name}" data-page="${page - 1}" ${page === 0 ? "disabled" : ""}>Back</button>
    <span class="dots">${places}</span>
    <button class="button" data-do="${name}" data-page="${page + 1}" ${page === pages - 1 ? "disabled" : ""}>Next</button></div>`;
}

const PAUSE_MS = 150;  // one turn of the wheel is many events

/** The wheel over `element` calls turn(1) or turn(-1). */
export function turnWithTheWheel(element, turn) {
  if (!element) return;
  let resting = false;
  element.addEventListener("wheel", event => {
    event.preventDefault();
    if (resting || Math.abs(event.deltaY) < 8) return;
    resting = true;
    setTimeout(() => resting = false, PAUSE_MS);
    turn(Math.sign(event.deltaY));
  }, { passive: false });
}

/**
 * A table that shows as many rows as there is room for and never scrolls. It is drawn into
 * an element that has its height from the layout.
 */
export class PagedTable {
  /**
   * `columns`: what the style sheet calls --columns. `head`: HTML of the heading's cells, or "".
   * `least`, `most`: the height of a row in pixels. `widest`: where there is more room than
   * that many pixels, the rows stand in two or more blocks next to each other. `shows`: the
   * number of a row, the table opens at its page.
   */
  constructor(element, { columns, head, rows, row, empty = "Nothing yet.", least = 24, most = least, widest = Infinity, shows = 0 }) {
    Object.assign(this, { element, columns, head, rows, row, empty, least, most, widest, shows, page: null });
    turnWithTheWheel(element, by => this.turn(by));
    element.addEventListener("click", event => {
      const button = event.target.closest("[data-do='turn-page']");
      if (button && !button.disabled) { event.stopPropagation(); this.goTo(+button.dataset.page); }
    });
    this.draw();
  }

  turn(by) { this.goTo(this.page + by); }

  goTo(page) {
    this.page = page;
    this.draw();
  }

  draw() {
    const HEAD = this.head ? 26 : 0, PAGER = 32, { element, least, most, widest } = this;
    const blocks = Math.max(1, Math.floor(element.clientWidth / widest)), needed = Math.ceil(this.rows.length / blocks);
    const room = element.clientHeight - HEAD, fits = Math.max(1, Math.floor(room / least));
    const deep = needed <= fits ? Math.max(needed, Math.floor(room / most)) : Math.max(1, Math.floor((room - PAGER) / least));
    const { rows, page, pages } = onPage(this.rows, this.page ?? Math.floor(this.shows / (deep * blocks)), deep * blocks);
    this.page = page;
    const block = i => `${HEAD ? `<div class="head">${this.head}</div>` : ""}${Array.from({ length: deep }, (_, at) => rows[i * deep + at]).map(row => row ? this.row(row) : "<div></div>").join("")}`;
    element.innerHTML = this.rows.length ? `
      <div class="players table ${HEAD ? "" : "headless"}" style="--columns:${this.columns};--deep:${deep};--blocks:${blocks}">${Array.from({ length: blocks }, (_, i) => block(i)).join("")}</div>
      ${pager("turn-page", page, pages)}` : `<p class="empty">${this.empty}</p>`;
  }
}

export const tableIn = (root, selector, options) => $(selector, root) && new PagedTable($(selector, root), options);
