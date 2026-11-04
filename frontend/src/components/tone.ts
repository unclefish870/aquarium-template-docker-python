// The colours the template's components take from the theme (STK-06): Tabler's theme colours on the tokens of
// ui.json, and the named palette for avatars and tags. A colour never says something alone; the component says it in
// words too (UI-14).

/** A theme colour: the accent, muted, and the colours of success, information, warning and danger. */
export type Tone = "primary" | "secondary" | "success" | "info" | "warning" | "danger";

/** How many colours the palette of ui.json names: `color-palette-1` to `color-palette-8`. */
export const PALETTE_SIZE = 8;

/** The palette colour of a name, from 1 to PALETTE_SIZE: the same name always gets the same colour. */
export function paletteOf(name: string): number {
  let hash = 0;
  for (const character of name) {
    hash = (hash * 31 + (character.codePointAt(0) ?? 0)) % 2_147_483_647;
  }
  return (hash % PALETTE_SIZE) + 1;
}
