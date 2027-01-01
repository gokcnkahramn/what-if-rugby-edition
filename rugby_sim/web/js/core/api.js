/** Talks to the game's own server. */

/** Why something can't be done, in words for whoever plays. The server's own have a `status`. */
export class Problem extends Error {}

async function ask(path, options) {
  let answer;
  try {
    answer = await fetch(path, options);
  } catch {
    throw new Problem("The game isn't running any more. Start it again and reload this page.");
  }
  const body = await answer.json().catch(() => ({ error: `The game couldn't answer (${answer.status}).` }));
  if (!answer.ok) throw Object.assign(new Problem(body.error || "That didn't work."), { status: answer.status });
  return body;
}

export const get = path => ask(path);
export const remove = path => ask(path, { method: "DELETE" });
export const post = (path, body = {}) =>
  ask(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

const asked = new Map();

/** Like `get`, for what stays the same as long as the game runs: asked only once. */
export function getOnce(path) {
  if (!asked.has(path)) asked.set(path, get(path).catch(error => { asked.delete(path); throw error; }));
  return asked.get(path);
}
