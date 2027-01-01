/** The fields that ask for a source: what kind, then its own questions. */

import { esc, optionsHtml } from "../core/html.js";
import { KINDS, answered, anyOther } from "./sources.js";

const EVERY_KIND = Object.keys(KINDS);

export class SourcePicker {
  /**
   * `source`: what is chosen at first. `changed(source)`: called after each answer.
   * `kinds`: which of KINDS can be chosen. `name`: something of its own if two are on a screen.
   */
  constructor(source, changed, { kinds = EVERY_KIND, name = "source" } = {}) {
    Object.assign(this, { source, changed, kinds, name, asked: [] });
    const ask = (field, value) => this.choose({ ...this.source, [field]: value });
    this.does = {
      [`${name}-kind`]: value => this.choose({ ...this.source, kind: value }),
      [`${name}-any`]: async () => this.choose(await anyOther(this.source.kind)),
      ...Object.fromEntries(["league", "team", "season", "year"].map(field => [`${name}-${field}`, value => ask(field, value)])),
    };
  }

  /** Finds out what can be answered. Has to be called once before html(). */
  async choose(source = this.source) {
    const { source: complete, asked } = await answered(source, this.source);
    Object.assign(this, { source: complete, asked });
    await this.changed(complete);
  }

  html() {
    const kind = `<select class="pick" data-change="${this.name}-kind" aria-label="Where from">${optionsHtml(this.kinds.map(key => [key, KINDS[key].label]), this.source.kind)}</select>`;
    return kind + this.asked.map(([field, options]) =>
      `<select class="pick" data-change="${this.name}-${field}" aria-label="${esc(field)}">${optionsHtml(options, this.source[field])}</select>`).join("");
  }
}
