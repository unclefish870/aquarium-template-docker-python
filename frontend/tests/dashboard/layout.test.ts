// Where the tiles of a dashboard stand (block dashboard): the layouts of all dashboards of the user, kept by the
// module dashboard (`type layout`), tiles without a place after the others, and the layout of one dashboard stored
// once a moment after the last change (`edit layout`), at the version the view showed; again after a change of another
// dashboard, never over a change of this one in another window.
import { flushPromises } from "@vue/test-utils";
import * as fc from "fast-check";
import { HttpResponse, http } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import type { LayoutReport } from "../../src/api/generated";
import { useFeedback } from "../../src/app/feedback";
import {
  arrange,
  COLUMNS,
  type Place,
  SAVE_AFTER,
  samePlaces,
  type Tile,
  useDashboardLayout,
} from "../../src/dashboard/layout";
import { mountPart, unmountAll } from "../app/mount";
import { server } from "../server";

afterEach(unmountAll);

const TILES: Tile[] = [
  { id: "a", title: "A", w: 6, h: 2 },
  { id: "b", title: "B", w: 6, h: 2 },
  { id: "c", title: "C", w: 4, h: 3, minW: 3 },
];

describe("the layouts", () => {
  it("put tiles without a place in rows below the others and drop places of tiles that are gone", () => {
    expect(arrange(TILES, [])).toEqual([
      { id: "a", x: 0, y: 0, w: 6, h: 2 },
      { id: "b", x: 6, y: 0, w: 6, h: 2 },
      { id: "c", x: 0, y: 2, w: 4, h: 3 },
    ]);
    const stored: Place[] = [
      { id: "b", x: 0, y: 0, w: 12, h: 1 },
      { id: "gone", x: 0, y: 1, w: 3, h: 1 },
    ];
    expect(arrange(TILES, stored)).toEqual([
      { id: "b", x: 0, y: 0, w: 12, h: 1 },
      { id: "a", x: 0, y: 1, w: 6, h: 2 },
      { id: "c", x: 6, y: 1, w: 4, h: 3 },
    ]);
  });

  it("keep a stored place within the grid and the tile's least size", () => {
    expect(arrange(TILES, [{ id: "c", x: 11, y: 0, w: 1, h: 1 }])[0]).toEqual({
      id: "c",
      x: 9,
      y: 0,
      w: 3,
      h: 1,
    });
    const tall: Tile = { id: "t", title: "T", w: 2, h: 4, minH: 3 };
    expect(arrange([tall], [{ id: "t", x: 0, y: 0, w: 2, h: 1 }])).toEqual([
      { id: "t", x: 0, y: 0, w: 2, h: 3 },
    ]);
  });

  it("keep only the first stored place of a tile", () => {
    const twice: Place[] = [
      { id: "a", x: 0, y: 0, w: 6, h: 2 },
      { id: "a", x: 6, y: 4, w: 6, h: 2 },
    ];
    expect(arrange([TILES[0] as Tile], twice)).toEqual([twice[0]]);
  });

  it("are the same with the same places in any order", () => {
    const one = arrange(TILES, []);
    expect(samePlaces(one, [...one].reverse())).toBe(true);
    expect(samePlaces(one, [{ ...one[0], x: 1 } as Place, ...one.slice(1)])).toBe(false);
  });
});

/** The account's layouts as `type layout --user` shows them. */
function report(stored: Record<string, Place[]>, version: number): LayoutReport {
  return {
    schema_version: 1,
    account: "ada",
    version,
    dashboards: Object.entries(stored)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, places]) => ({ name, places })),
    changed: false,
  };
}

/**
 * The account's layouts behind the API: what the program sent, and how often it read them. The first `conflicts`
 * changes are refused as changed in between, every change with `failure` as another error.
 */
function account(
  stored: Record<string, Place[]>,
  conflicts = 0,
  hold?: Promise<void>,
  failure?: number,
) {
  const sent: { path: string; body: Record<string, unknown>; version: string | null }[] = [];
  const reads = { count: 0 };
  const layouts = { ...stored };
  let version = 3;
  let refused = conflicts;
  const changed =
    (path: string) =>
    async ({ request }: { request: Request }) => {
      // `edit` posts its arguments, `del` sends them in the query.
      const body =
        path === "edit"
          ? ((await request.json()) as Record<string, unknown>)
          : Object.fromEntries(new URL(request.url).searchParams);
      sent.push({ path, body, version: request.headers.get("If-Match") });
      await hold;
      if (failure !== undefined) {
        return HttpResponse.json(
          { error: { code: "broken", message: "The disk is full." } },
          { status: failure },
        );
      }
      if (refused > 0) {
        refused -= 1;
        version += 1;
        return HttpResponse.json(
          { error: { code: "changed", message: "changed" } },
          { status: 412 },
        );
      }
      const name = String(body.dashboard);
      if (path === "edit") {
        layouts[name] = JSON.parse(String(body.places)) as Place[];
      } else {
        Reflect.deleteProperty(layouts, name);
      }
      version += 1;
      return HttpResponse.json({ ...report(layouts, version), changed: true });
    };
  server.use(
    http.get("/api/v1/type/layout", () => {
      reads.count += 1;
      return HttpResponse.json(report(layouts, version));
    }),
    http.post("/api/v1/edit/layout", changed("edit")),
    http.delete("/api/v1/del/layout", changed("del")),
  );
  return Object.assign(sent, { reads, layouts });
}

async function dashboard(name: string) {
  let found: ReturnType<typeof useDashboardLayout> | undefined;
  await mountPart(
    defineComponent({
      setup() {
        found = useDashboardLayout(name);
        return () => h("div");
      },
    }),
  );
  await flushPromises();
  await flushPromises();
  if (found === undefined) {
    throw new Error("the layout was not made");
  }
  return found;
}

// The moment after the last change passes at once: only the timers are faked, the answers of the server still
// come as promises.
const later = () => vi.advanceTimersByTimeAsync(SAVE_AFTER + 100);

describe("the layout of a dashboard", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const MAIN: Place[] = [{ id: "a", x: 0, y: 0, w: 6, h: 2 }];
  const OTHER: Place[] = [{ id: "z", x: 0, y: 0, w: 3, h: 1 }];

  it("is the user's stored one, by the dashboard's name", async () => {
    account({ main: MAIN, other: OTHER });
    const layout = await dashboard("main");
    expect(layout.ready.value).toBe(true);
    expect(layout.layout.value).toEqual(MAIN);
  });

  it("is stored once after the last change, with the other dashboards kept, at the version read", async () => {
    const sent = account({ main: MAIN, other: OTHER });
    const layout = await dashboard("main");
    const moved = [{ id: "a", x: 6, y: 0, w: 6, h: 2 }];
    layout.change([{ id: "a", x: 3, y: 0, w: 6, h: 2 }]);
    layout.change(moved);
    expect(layout.layout.value).toEqual(moved);
    await later();
    await vi.waitFor(() => expect(sent.layouts).toEqual({ main: moved, other: OTHER }));
    expect(sent).toHaveLength(1);
    expect(sent[0]?.version).toBe('"3"');
    expect(sent[0]).toMatchObject({ path: "edit", body: { dashboard: "main", user: "ada" } });
    expect(JSON.parse(String(sent[0]?.body.places))).toEqual(moved);
  });

  it("is stored at the new version after a change of another dashboard in between", async () => {
    const sent = account({ main: MAIN }, 1);
    const layout = await dashboard("main");
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    await vi.waitFor(() => expect(sent.map((one) => one.version)).toEqual(['"3"', '"4"']));
  });

  it("shows a change another window made to it, says so, and never stores its own over it", async () => {
    const sent = account({ main: MAIN }, 1);
    const layout = await dashboard("main");
    const theirs = [{ id: "a", x: 6, y: 1, w: 6, h: 2 }];
    sent.layouts.main = theirs; // another window stored it meanwhile
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    await vi.waitFor(() => expect(layout.layout.value).toEqual(theirs));
    expect(useFeedback().notes.at(-1)).toMatchObject({ kind: "warning" });
    expect(sent).toHaveLength(1);
    expect(sent.layouts.main).toEqual(theirs);
  });

  it("keeps a change made while the one before is being stored, and stores it after", async () => {
    let release = () => {};
    const sent = account({ main: MAIN }, 0, new Promise<void>((resolve) => (release = resolve)));
    const layout = await dashboard("main");
    const first = [{ id: "a", x: 1, y: 0, w: 6, h: 2 }];
    const second = [{ id: "a", x: 2, y: 0, w: 6, h: 2 }];
    layout.change(first);
    await later();
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    layout.change(second);
    release();
    await flushPromises();
    await flushPromises();
    expect(layout.layout.value).toEqual(second);
    await later();
    await vi.waitFor(() => expect(sent).toHaveLength(2));
    expect(JSON.parse(String(sent[1]?.body.places))).toEqual(second);
    expect(layout.layout.value).toEqual(second);
  });

  it("goes back to the tiles' order", async () => {
    const sent = account({ main: MAIN });
    const layout = await dashboard("main");
    await layout.reset();
    expect(layout.layout.value).toEqual([]);
    expect(sent[0]).toMatchObject({
      path: "del",
      body: { dashboard: "main", user: "ada" },
      version: '"3"',
    });
    expect(sent.layouts).toEqual({});
  });

  it("keeps the other dashboards' layouts when one goes back, and forgets a change not yet stored", async () => {
    const sent = account({ main: MAIN, other: OTHER });
    const layout = await dashboard("main");
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await layout.reset();
    const calls = vi.spyOn(globalThis, "fetch");
    await later();
    expect(calls).not.toHaveBeenCalled(); // the change waiting before the reset is never sent
    calls.mockRestore();
    expect(sent).toHaveLength(1);
    expect(sent[0]?.path).toBe("del");
    expect(sent.layouts).toEqual({ other: OTHER });
  });

  it("is busy while it stores, and reads the layouts again after", async () => {
    let release = () => {};
    const sent = account({ main: MAIN }, 0, new Promise<void>((resolve) => (release = resolve)));
    const layout = await dashboard("main");
    expect(layout.busy.value).toBe(false);
    const reads = sent.reads.count;
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    expect(layout.busy.value).toBe(true);
    release();
    // The version is the one the view showed: one read after the write, as the cache was told.
    await vi.waitFor(() => expect(sent.reads.count).toBe(reads + 1));
    expect(layout.busy.value).toBe(false);
  });

  it("says why a layout could not be stored, and tries a refused one only once more", async () => {
    const failed = account({ main: MAIN }, 0, undefined, 507);
    const layout = await dashboard("main");
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    await vi.waitFor(() =>
      expect(useFeedback().notes.at(-1)).toMatchObject({
        text: "The disk is full.",
        kind: "danger",
      }),
    );
    expect(failed).toHaveLength(1);
    expect(layout.busy.value).toBe(false);

    unmountAll();
    const conflicted = account({ main: MAIN }, 5);
    const again = await dashboard("main");
    await again.reset();
    expect(conflicted).toHaveLength(2);
    expect(useFeedback().notes.at(-1)?.kind).toBe("danger");
    expect(again.busy.value).toBe(false);
  });

  it("is not ready before the layouts are read", async () => {
    let release = () => {};
    const hold = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get("/api/v1/type/layout", async () => {
        await hold;
        return HttpResponse.json(report({ main: MAIN }, 3));
      }),
    );
    const layout = await dashboard("main");
    expect(layout.ready.value).toBe(false);
    expect(layout.layout.value).toEqual([]);
    release();
    await flushPromises();
    await flushPromises();
    expect(layout.ready.value).toBe(true);
    expect(layout.layout.value).toEqual(MAIN);
  });
});

describe("any layout", () => {
  const id = fc.stringMatching(/^[a-z]{1,4}$/);

  it("gives every tile one place inside the grid, whatever was stored", async () => {
    const tile = fc.record({
      id,
      title: fc.constant("tile"),
      w: fc.integer({ min: 1, max: 20 }),
      h: fc.integer({ min: 1, max: 6 }),
      minW: fc.option(fc.integer({ min: 1, max: COLUMNS }), { nil: undefined }),
    });
    const stored = fc.record({
      id,
      x: fc.nat(40),
      y: fc.nat(40),
      w: fc.integer({ min: 1, max: COLUMNS }),
      h: fc.integer({ min: 1, max: 6 }),
    });
    await fc.assert(
      fc.property(
        fc.uniqueArray(tile, { selector: (one) => one.id }),
        fc.array(stored),
        (tiles, places) => {
          const arranged = arrange(tiles, places);
          expect(arranged.map((one) => one.id).sort()).toEqual(tiles.map((one) => one.id).sort());
          for (const one of arranged) {
            expect(one.x).toBeGreaterThanOrEqual(0);
            expect(one.w).toBeGreaterThanOrEqual(1);
            expect(one.x + one.w).toBeLessThanOrEqual(COLUMNS);
          }
        },
      ),
    );
  });
});
