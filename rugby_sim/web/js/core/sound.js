/** The crowd. */

import { keep, recall } from "./keep.js";

const CHEER_MS = 2500;  // the recording goes on much longer than a try is celebrated

export const soundIsOn = () => recall("sound", true);

export function switchSound() {
  keep("sound", !soundIsOn());
}

export function cheer() {
  if (!soundIsOn()) return;
  const crowd = new Audio("/sfx/crowd_cheer.ogg");
  crowd.play().then(() => setTimeout(() => crowd.pause(), CHEER_MS)).catch(() => { /* not allowed before the first click */ });
}
