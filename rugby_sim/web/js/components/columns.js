/** A table described by its columns, for a PagedTable. */

/** The window of a wide monitor: the same border as in the styles. */
export const isWide = () => innerWidth >= 2400;

/**
 * `columns`: [[heading, width, row => HTML, classes], ...]. One with the class "wide" is there
 * only on a wide window. `classes(row)` and `data(row)` are what a whole row gets; with data,
 * a data-do for example, it can be clicked.
 */
export function byColumns(columns, { classes = () => "", data = () => "", ...options }) {
  const shown = columns.filter(([, , , how = ""]) => !how.includes("wide") || isWide());
  const cells = html => shown.map(([heading, , value, how = ""]) => `<span class="${how}">${html(heading, value)}</span>`).join("");
  return {
    ...options,
    columns: shown.map(([, width]) => width).join(" "),
    head: shown.some(([heading]) => heading) ? cells(heading => heading) : "",
    row: row => `<div class="${data(row) ? "player" : "line"} ${classes(row)}" ${data(row)}>${cells((_, value) => value(row))}</div>`,
  };
}
