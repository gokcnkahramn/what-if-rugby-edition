/** Files of the person who plays: what is saved to the computer and read from it. */

import { Problem } from "./api.js";

export function saveFile(name, text, type = "application/json") {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/** A button that opens a file; `name`: the action that gets it, see html.js. */
export const fileButton = (name, label, accept = "application/json") =>
  `<label class="button">${label}<input type="file" accept="${accept}" data-change="${name}" hidden></label>`;

/** What is in the file of such a button. Throws if it isn't what the game has saved. */
export async function readJson(field) {
  const [file] = field.files;
  field.value = "";  // the same file can be opened again
  try {
    return JSON.parse(await file.text());
  } catch {
    throw new Problem(`${file.name} isn't a file this game has saved.`);
  }
}
