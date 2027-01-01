/** Days, as the server writes them ("20251018"), in words. */

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

const parts = day => [+day.slice(0, 4), +day.slice(4, 6) - 1, +day.slice(6, 8)];

/** "18 Oct" */
export function shortDay(day) {
  if (!day) return "";
  const [, month, date] = parts(day);
  return `${date} ${MONTHS[month].slice(0, 3)}`;
}

/** "Saturday 18 October" */
export function longDay(day) {
  if (!day) return "";
  const [, month, date] = parts(day);
  return `${WEEKDAYS[new Date(...parts(day)).getDay()]} ${date} ${MONTHS[month]}`;
}
