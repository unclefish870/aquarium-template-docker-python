// Where the tiles of a dashboard stand (block dashboard): a layout per account on the server, kept by the module
// dashboard (`type layout`, `edit layout`, `del layout`, UI-14), never in the browser (STK-04). An account keeps the
// layouts of all dashboards of the program by their names; a layout is the place and size of each tile on a grid of
// COLUMNS columns. A tile without a place, a new one for instance, is put after the others; a place of a tile that is
// gone is dropped. The server refuses a layout the grid cannot hold, so the view never gets one.
import { useQuery, useQueryCache } from "@pinia/colada";
import { useDebounceFn } from "@vueuse/core";
import { computed, type MaybeRefOrGetter, ref, toValue, watch } from "vue";
import { delLayout, editLayout, keys, type LayoutReport, typeLayout } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, useFeedback } from "../app/feedback";
import { sessionQuery, useTexts } from "../app/session";

/** The columns of the grid; a narrow screen shows the tiles as one column, in their order. */
export const COLUMNS = 12;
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

/** Where a tile stands: column and row of its top left corner, its width and height in cells. */
export type Place = LayoutReport["dashboards"][number]["places"][number];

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
 * The layout of one dashboard of the signed-in account: read with the account's layouts, stored a moment after the
 * last change at the version the view showed (`If-Match`). When the server refuses it as changed meanwhile (412),
 * the layouts are read again: a change of another dashboard only, the account's document being one, is no conflict,
 * and the layout is stored at the new version; a change of this dashboard in another window wins, the view shows it
 * and says so, and the change made here is not kept, so that two windows never overwrite each other unseen. The
 * server changes only this dashboard. `reset()` removes it, so the tiles stand in their order again.
 */
export function useDashboardLayout(name: MaybeRefOrGetter<string>) {
  const { t } = useTexts();
  const feedback = useFeedback();
  const cache = useQueryCache();
  const session = useQuery(sessionQuery);
  const own = computed(() => ({ user: session.data.value?.account.name ?? "" }));
  const kept = useQuery({
    key: () => keys.typeLayout(own.value),
    query: ({ signal }) => typeLayout(own.value, { signal }),
    enabled: () => session.data.value !== undefined,
  });
  const placesIn = (report: LayoutReport | undefined): Place[] =>
    report?.dashboards.find((one) => one.name === toValue(name))?.places ?? [];
  const ready = computed(() => kept.data.value !== undefined);
  /** The layout the view shows: the stored one, then every change the user makes. */
  const layout = ref<Place[]>([]);
  const busy = ref(false);
  let waiting: Place[] | null = null;
  /** The stored layout the view's changes start from, and its version, for `If-Match`. */
  let basis: { version: number; places: Place[] } | null = null;

  watch(
    () => kept.data.value,
    (report) => {
      if (report === undefined || waiting !== null) {
        return; // a change of the user's waits: it was made on the basis it has
      }
      basis = { version: report.version, places: placesIn(report) };
      if (!samePlaces(basis.places, layout.value)) {
        layout.value = basis.places;
      }
    },
    { immediate: true },
  );

  /**
   * Sends a change at the version of its basis. After a refusal as changed meanwhile it is sent once more at the new
   * version when this dashboard stayed as it was; otherwise the other change wins: `false`.
   */
  async function write(send: (version: number) => Promise<LayoutReport>): Promise<boolean> {
    for (const attempt of [1, 2]) {
      const before = basis ?? { version: 0, places: [] };
      try {
        const report = await send(before.version);
        basis = { version: report.version, places: placesIn(report) };
        return true;
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 412) || attempt === 2) {
          throw error;
        }
      }
      const now = await typeLayout(own.value);
      const theirs = placesIn(now);
      basis = { version: now.version, places: theirs };
      if (!samePlaces(theirs, before.places)) {
        waiting = null;
        layout.value = theirs;
        feedback.notify(t("vue.dashboard.changed_elsewhere"), "warning");
        return false;
      }
    }
    return false;
  }

  async function store(): Promise<void> {
    const places = waiting;
    if (places === null) {
      return;
    }
    busy.value = true;
    try {
      const sent = { dashboard: toValue(name), places: JSON.stringify(places), ...own.value };
      await write((version) => editLayout(sent, { ifMatch: version }));
    } catch (error) {
      feedback.notify(problem(error, t), "danger");
    } finally {
      // A change made while this one was being stored waits for its own turn.
      if (waiting === places) {
        waiting = null;
      }
      busy.value = false;
      await cache.invalidateQueries({ key: ["api", "type_layout"] });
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
      const sent = { dashboard: toValue(name), ...own.value };
      await write((version) => delLayout(sent, { ifMatch: version }));
    } catch (error) {
      feedback.notify(problem(error, t), "danger");
    } finally {
      busy.value = false;
      await cache.invalidateQueries({ key: ["api", "type_layout"] });
    }
  }

  return { layout, ready, busy, change, reset };
}
