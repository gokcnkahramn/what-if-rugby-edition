/** The minute of a match, as a scoreboard shows it. */

export const minuteText = minute => `${Math.max(1, minute)}'`;

export function clockText({ minute, finished, kicked_off }) {
  if (finished) return "Full time";
  return kicked_off ? minuteText(minute) : "";
}
