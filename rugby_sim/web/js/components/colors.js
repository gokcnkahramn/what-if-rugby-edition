/** Sums with colours, all of them written like "#1f4a33". */

const parts = hex => [1, 3, 5].map(at => parseInt(hex.slice(at, at + 2), 16));
const written = rgb => "#" + rgb.map(part => Math.round(part).toString(16).padStart(2, "0")).join("");

export const mixed = (hex, other, share) =>
  written(parts(hex).map((part, i) => part + (parts(other)[i] - part) * share));

/** 0 for black, 1 for white, as an eye sees it (WCAG). */
export function brightness(hex) {
  const [r, g, b] = parts(hex).map(part => part / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}

/** The colour itself, or as much lighter as it has to be to show on the dark panels. */
export function visible(hex) {
  const PANEL = .013, ENOUGH = 3;
  let shown = hex;
  for (let share = .1; (brightness(shown) + .05) / (PANEL + .05) < ENOUGH; share += .1) shown = mixed(hex, "#ffffff", share);
  return shown;
}

const TOO_CLOSE = 90, AS_GOOD_AS_BLACK = .03;
const distance = (one, other) => Math.hypot(...parts(one).map((part, i) => part - parts(other)[i]));  // 0 to 441
const isRed = ([r, g, b]) => r - g > 90 && r > b;
const isGreen = ([r, g, b]) => g - r > 60 && g > b;

/**
 * Would anybody mix up two shirts of these colours? From afar that also goes for black and
 * navy blue, and for red and green: one man in twelve can't tell them apart, and World Rugby
 * doesn't allow the two in one match any more.
 */
export function lookAlike(one, other) {
  const both = [one, other];
  return distance(one, other) < TOO_CLOSE || both.every(color => brightness(color) < AS_GOOD_AS_BLACK)
    || (both.some(color => isRed(parts(color))) && both.some(color => isGreen(parts(color))));
}
