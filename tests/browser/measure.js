/**
 * What is wrong with the layout of the page right now, one sentence for each fault. The page
 * never scrolls, so whatever doesn't fit can't be reached.
 */
() => {
  const faults = new Set(), { innerWidth: width, innerHeight: height } = window, page = document.documentElement;
  const seen = element => element.getBoundingClientRect().width > 0;
  const all = selector => [...document.querySelectorAll(selector)].filter(seen);
  const called = ({ id, tagName, classList }) => (id ? `#${id}` : "") + [...classList].map(name => `.${name}`).join("") || tagName;
  const fault = (element, what) => faults.add(`${called(element)} ${what}`);

  for (const { scrollWidth, scrollHeight } of [page, document.body]) {
    if (scrollWidth > width || scrollHeight > height) faults.add(`the page is ${scrollWidth}x${scrollHeight}`);
  }

  // The commentary is the one list whose older lines may be out of sight.
  for (const element of all(".bar, .rail, .tabs, .screen, .window, .bar *, .rail *, .tabs *, .screen *, .window *")) {
    if (element.closest("svg, .told")) continue;
    const { right, bottom } = element.getBoundingClientRect(), { overflowX, overflowY } = getComputedStyle(element);
    if (right > width + 1 || bottom > height + 1) fault(element, `ends at ${Math.round(right)},${Math.round(bottom)}, outside the window`);
    if (overflowY === "hidden" && element.scrollHeight > element.clientHeight + 2 && !element.matches(SHORTENED)) {
      fault(element, `shows ${element.clientHeight} of its ${element.scrollHeight} px`);
    }
    if (overflowX === "hidden" && element.scrollWidth > element.clientWidth + 2 && !element.matches(SHORTENED)) {
      fault(element, `is cut at the side, ${element.clientWidth} of ${element.scrollWidth} px`);
    }
  }
  for (const element of all(".screen > *, .column > *, .panel > *")) {
    const inside = element.getBoundingClientRect(), around = element.parentElement.getBoundingClientRect();
    if (inside.bottom > around.bottom + 1.5 || inside.right > around.right + 1.5) fault(element, `sticks out of ${called(element.parentElement)}`);
  }
  // A word that is longer than its line runs on over whatever stands next to it.
  for (const text of all(".screen b, .screen p, .screen small, .screen em, .screen td, .screen label, .screen button")) {
    const { display, overflowX } = getComputedStyle(text), says = [...text.childNodes].some(({ nodeType, data }) => nodeType === 3 && data.trim());
    if (says && display !== "inline" && overflowX === "visible" && text.scrollWidth > text.clientWidth + 2) fault(text, `has no room for "${text.innerText.trim()}"`);
  }
  for (const button of all(".segments button, .continue, .tabs button")) {
    if (button.scrollWidth > button.clientWidth + 1) fault(button, `can't show all of "${button.textContent.trim()}"`);
  }
  for (const row of all(".players > .player")) {
    if (row.getBoundingClientRect().height < 19) fault(row, `is only ${row.getBoundingClientRect().height.toFixed(1)} px high`);
    if (getComputedStyle(row).display !== "grid") fault(row, "isn't in line with the columns of its table");
  }
  for (const picture of all("img")) {
    if (picture.complete && !picture.naturalWidth) faults.add(`no picture at ${picture.getAttribute("src")}`);
  }
  return [...faults];
}
