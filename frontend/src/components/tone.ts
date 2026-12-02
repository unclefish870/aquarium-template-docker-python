// The colors the template's components take from the theme (STK-06): Tabler's theme colors on the tokens of
// ui.json, and the named palette for avatars and tags. A color never says something alone; the component says it in
// words too (UI-14).

/** A theme color: the accent, muted, and the colors of success, information, warning and danger. */
export type Tone = "primary" | "secondary" | "success" | "info" | "warning" | "danger";

/** How many colors the palette of ui.json names: `color-palette-1` to `color-palette-8`. */
export const PALETTE_SIZE = 8;

/** The palette color of a name, from 1 to PALETTE_SIZE: the same name always gets the same color. */
export function paletteOf(name: string): number {
  let hash = 0;
  for (const character of name) {
    hash = (hash * 31 + (character.codePointAt(0) ?? 0)) % 2_147_483_647;
  }
  return (hash % PALETTE_SIZE) + 1;
}
