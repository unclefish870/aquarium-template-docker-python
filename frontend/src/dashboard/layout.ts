// Where the tiles of a dashboard stand (block dashboard): a layout per account on the server, as the account's own
// setting `ui.dashboard` (`set ui.dashboard <JSON> --user <itself>`, UI-08), never in the browser (STK-04). The value
// holds the layouts of all dashboards of the program by their names, so that one setting serves them all; a layout is
// the place and size of each tile on a grid of COLUMNS columns. A tile without a place, a new one for instance, is
// put after the others; a place of a tile that is gone is dropped. A layout that cannot be read counts as none, so a
// broken value never breaks the view.
import { useQuery, useQueryCache } from "@pinia/colada";
import { useDebounceFn } from "@vueuse/core";
import { computed, type MaybeRefOrGetter, ref, toValue, watch } from "vue";
import { z } from "zod";
import { keys, set, setRead } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, useFeedback } from "../app/feedback";
import { sessionQuery, useTexts } from "../app/session";

/** The columns of the grid; a narrow screen shows the tiles as one column, in their order. */
export const COLUMNS = 12;
/** The setting that holds the layouts. */
const SETTING = "ui.dashboard";
/** Milliseconds after the last change before the layout is stored, so that a drag stores once. */
export const SAVE_AFTER = 800;

/** A tile as the view names it: its size without a stored place, and the smallest it may get. */
export interface Tile {
  id: string;
  title: string;
  w: number;
  h: number;
  minW?: number;
  minH?: number;
}

const place = z.object({
  id: z.string().min(1),
  x: z.number().int().min(0),
  y: z.number().int().min(0),
  w: z.number().int().min(1).max(COLUMNS),
  h: z.number().int().min(1),
});
const layouts = z.record(z.string(), z.array(place));

/** Where a tile stands: column and row of its top left corner, its width and height in cells. */
export type Place = z.infer<typeof place>;
export type Layouts = z.infer<typeof layouts>;

/** The layouts in the setting's value; none when it cannot be read. */
export function readLayouts(value: string | undefined): Layouts {
  if (value === undefined || value.trim() === "") {
    return {};
  }
  try {
    const parsed = layouts.safeParse(JSON.parse(value));
    return parsed.success ? parsed.data : {};
  } catch {
    return {};
  }
}

/**
 * The places of all tiles: the stored ones that still fit the grid, in their order, then every tile without one,
 * row by row below them. A width wider than the grid or narrower than the tile's least is put in bounds.
 */
export function arrange(tiles: readonly Tile[], stored: readonly Place[]): Place[] {
  const known = new Map(tiles.map((tile) => [tile.id, tile]));
  const kept: Place[] = [];
  for (const one of stored) {
    const tile = known.get(one.id);
    if (tile === undefined || kept.some((other) => other.id === one.id)) {
      continue;
    }
    const w = Math.min(Math.max(one.w, tile.minW ?? 1), COLUMNS);
    kept.push({ ...one, w, x: Math.min(one.x, COLUMNS - w), h: Math.max(one.h, tile.minH ?? 1) });
  }
  let y = kept.reduce((bottom, one) => Math.max(bottom, one.y + one.h), 0);
  let x = 0;
  let row = 0;
  for (const tile of tiles) {
    if (kept.some((one) => one.id === tile.id)) {
      continue;
    }
    const w = Math.min(tile.w, COLUMNS);
    if (x + w > COLUMNS) {
      y += row;
      x = 0;
      row = 0;
    }
    kept.push({ id: tile.id, x, y, w, h: tile.h });
    x += w;
    row = Math.max(row, tile.h);
  }
  return kept;
}

/** Two layouts are the same when every tile has the same place, in any order. */
export function samePlaces(one: readonly Place[], other: readonly Place[]): boolean {
  const key = (list: readonly Place[]) =>
    JSON.stringify(
      [...list]
        .sort((a, b) => a.id.localeCompare(b.id))
        .map(({ id, x, y, w, h }) => [id, x, y, w, h]),
    );
  return key(one) === key(other);
}

/**
 * The layout of one dashboard of the signed-in account: read with the account's settings, stored a moment after the
 * last change at the version it reads right before (`If-Match`); a change elsewhere in between is read again and the
 * layout stored on top of it, since the layout is the account's alone. `reset()` removes it, so the tiles stand in
 * their order again.
 */
export function useDashboardLayout(name: MaybeRefOrGetter<string>) {
  const { t } = useTexts();
  const feedback = useFeedback();
  const cache = useQueryCache();
  const session = useQuery(sessionQuery);
  const own = computed(() => ({ user: session.data.value?.account.name ?? "" }));
  const chosen = useQuery({
    key: () => keys.setRead(own.value),
    query: ({ signal }) => setRead(own.value, { signal }),
    enabled: () => session.data.value !== undefined,
  });
  const stored = computed(() => {
    const entry = chosen.data.value?.entries.find((one) => one.key === SETTING);
    return readLayouts(entry?.value)[toValue(name)] ?? [];
  });
  const ready = computed(() => chosen.data.value !== undefined);
  /** The layout the view shows: the stored one, then every change the user makes. */
  const layout = ref<Place[]>([]);
  const busy = ref(false);
  let waiting: Place[] | null = null;

  watch(
    stored,
    (now) => {
      if (waiting === null && !samePlaces(now, layout.value)) {
        layout.value = now;
      }
    },
    { immediate: true },
  );

  /** Writes the layouts with this one changed, at the version read right before; once more after a conflict. */
  async function write(change: (all: Layouts) => Layouts): Promise<void> {
    for (const attempt of [1, 2]) {
      const now = await setRead({ key: SETTING, ...own.value });
      const entry = now.entries.find((one) => one.key === SETTING);
      const next = change(readLayouts(entry?.value));
      const value =
        Object.keys(next).length === 0 ? { reset: true } : { value: JSON.stringify(next) };
      try {
        await set({ key: SETTING, ...value, ...own.value }, { ifMatch: now.version });
        return;
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 412) || attempt === 2) {
          throw error;
        }
      }
    }
  }

  async function store(): Promise<void> {
    const places = waiting;
    if (places === null) {
      return;
    }
    busy.value = true;
    try {
      await write((all) => ({ ...all, [toValue(name)]: places }));
    } catch (error) {
      feedback.notify(problem(error, t), "danger");
    } finally {
      // A change made while this one was being stored waits for its own turn.
      if (waiting === places) {
        waiting = null;
      }
      busy.value = false;
      await cache.invalidateQueries({ key: ["api", "set_read"] });
    }
  }
  const storeLater = useDebounceFn(store, SAVE_AFTER);

  /** Takes the layout the user made and stores it a moment later. */
  function change(places: Place[]): void {
    layout.value = places;
    waiting = places;
    void storeLater();
  }

  /** Removes the stored layout; the tiles stand in their order again. */
  async function reset(): Promise<void> {
    waiting = null;
    layout.value = [];
    busy.value = true;
    try {
      await write((all) =>
        Object.fromEntries(Object.entries(all).filter(([key]) => key !== toValue(name))),
      );
    } catch (error) {
      feedback.notify(problem(error, t), "danger");
    } finally {
      busy.value = false;
      await cache.invalidateQueries({ key: ["api", "set_read"] });
    }
  }

  return { layout, ready, busy, change, reset };
}
