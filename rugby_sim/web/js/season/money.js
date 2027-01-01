/** Amounts of money. Everything is in pounds. */

export const money = amount => `£${Math.round(amount || 0).toLocaleString("en-GB")}`;

/** "£80k", "£6.40m": for tables. */
export function brief(amount) {
  const value = Math.abs(amount || 0), sign = amount < 0 ? "–" : "";
  if (value >= 1e6) return `${sign}£${(value / 1e6).toFixed(value >= 1e8 ? 0 : value >= 1e7 ? 1 : 2)}m`;
  return `${sign}£${Math.round(value / 1000)}k`;
}
