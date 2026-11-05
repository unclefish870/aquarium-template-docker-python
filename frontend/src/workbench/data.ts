// What the server gives the workbench besides its examples (UI-12, web/workbench.py), only in development mode and
// behind the login, at /api/v1/workbench with its schema in the OpenAPI document (UI-18): every design token of
// ui.json in the light and the dark scheme, and every pair of colours the interface puts on top of each other, with
// its WCAG contrast as the program's start check computes it. The workbench loads it on use, through Vite's dev
// server too, which passes /api/ on to Django. It adds the APCA contrast of each pair (UI-14), as a second look
// beside WCAG, which stays the measure the checks use.
import { useQuery } from "@pinia/colada";
import { ColorSpace, contrastAPCA, sRGB } from "colorjs.io/fn";
import { keys, type Workbench, workbench } from "../api/generated";

export type Pair = Workbench["contrasts"][number];

/** The server's data for a section; the sections share one call. It fails outside development mode (404). */
export function useWorkbenchData() {
  return useQuery({ key: keys.workbench(), query: ({ signal }) => workbench({ signal }) });
}

ColorSpace.register(sRGB);

/** The APCA lightness contrast Lc of a pair, without its sign (dark on light and light on dark alike). */
export function apca(front: string, back: string): number {
  return Math.abs(contrastAPCA(back, front));
}

/** What text a contrast Lc carries, after the APCA guidelines; its name is the text vue.workbench.level.<level>. */
export type Level = "preferred" | "body" | "content" | "large" | "spot" | "low";

// The least Lc of each level, highest first: body text 75 (90 preferred), other content text 60, large text 45,
// spot text and the borders of controls 30.
const LEVELS: readonly (readonly [number, Level])[] = [
  [90, "preferred"],
  [75, "body"],
  [60, "content"],
  [45, "large"],
  [30, "spot"],
];

/** The level a contrast Lc reaches. */
export function level(lc: number): Level {
  return LEVELS.find(([least]) => lc >= least)?.[1] ?? "low";
}

/** A colour token: only these have a dark value and a swatch. */
export function isColor(name: string): boolean {
  return name.startsWith("color-");
}
