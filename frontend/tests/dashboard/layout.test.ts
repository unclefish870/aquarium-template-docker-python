// Where the tiles of a dashboard stand (block dashboard): the layouts of all dashboards in the user's setting
// `ui.dashboard`, a broken one read as none, tiles without a place after the others, and the layout stored once a
// moment after the last change, at the version read right before, again after a conflict.
import { flushPromises } from "@vue/test-utils";
import fc from "fast-check";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h } from "vue";
import type { SettingsView } from "../../src/api/generated";
import { useFeedback } from "../../src/app/feedback";
import {
  arrange,
  COLUMNS,
  type Place,
  readLayouts,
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
  it("are read from the setting, a broken one as none", () => {
    const one = [{ id: "a", x: 0, y: 0, w: 6, h: 2 }];
    expect(readLayouts(JSON.stringify({ main: one }))).toEqual({ main: one });
    expect(readLayouts("")).toEqual({});
    expect(readLayouts(undefined)).toEqual({});
    expect(readLayouts("{not json")).toEqual({});
    expect(readLayouts(JSON.stringify({ main: [{ ...one[0], id: "" }] }))).toEqual({});
    expect(readLayouts(JSON.stringify({ main: [{ ...one[0], y: -1 }] }))).toEqual({});
    expect(readLayouts(JSON.stringify({ main: [{ id: "a", x: -1, y: 0, w: 6, h: 2 }] }))).toEqual(
      {},
    );
    expect(
      readLayouts(JSON.stringify({ main: [{ id: "a", x: 0, y: 0, w: COLUMNS + 1, h: 2 }] })),
    ).toEqual({});
  });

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

/** The account's settings as `set --user` shows them, with the layouts in `ui.dashboard`. */
function settings(value: string, version: number): SettingsView {
  return {
    schema_version: 1,
    entries: [
      { key: "ui.dashboard", value, default: "{}", source: value === "{}" ? "default" : "user" },
    ],
    changed: false,
    version,
    before: [],
  };
}

/**
 * The account's settings behind the API: what the program sent, and how often it read them. The first `conflicts`
 * writes are refused as changed in between, every write with `failure` as another error.
 */
function account(
  stored: Record<string, Place[]>,
  conflicts = 0,
  hold?: Promise<void>,
  failure?: number,
) {
  const sent: { body: Record<string, unknown>; version: string | null }[] = [];
  const reads = { count: 0 };
  let value = JSON.stringify(stored);
  let version = 3;
  let refused = conflicts;
  server.use(
    http.get("/api/v1/set", () => {
      reads.count += 1;
      return HttpResponse.json(settings(value, version));
    }),
    http.post("/api/v1/set", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      sent.push({ body, version: request.headers.get("If-Match") });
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
      value = typeof body.value === "string" ? body.value : "{}";
      version += 1;
      return HttpResponse.json({ ...settings(value, version), changed: true });
    }),
  );
  return Object.assign(sent, { reads });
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

const later = () => new Promise((resolve) => setTimeout(resolve, SAVE_AFTER + 100));

describe("the layout of a dashboard", () => {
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
    await flushPromises();
    expect(sent).toHaveLength(1);
    expect(sent[0]?.version).toBe('"3"');
    expect(sent[0]?.body).toMatchObject({ key: "ui.dashboard", user: "ada" });
    expect(JSON.parse(String(sent[0]?.body.value))).toEqual({ main: moved, other: OTHER });
  });

  it("is stored on top of a change in between", async () => {
    const sent = account({ main: MAIN }, 1);
    const layout = await dashboard("main");
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    await flushPromises();
    expect(sent.map((one) => one.version)).toEqual(['"3"', '"4"']);
  });

  it("keeps a change made while the one before is being stored, and stores it after", async () => {
    let release = () => {};
    const sent = account({ main: MAIN }, 0, new Promise<void>((resolve) => (release = resolve)));
    const layout = await dashboard("main");
    const first = [{ id: "a", x: 1, y: 0, w: 6, h: 2 }];
    const second = [{ id: "a", x: 2, y: 0, w: 6, h: 2 }];
    layout.change(first);
    await later();
    expect(sent).toHaveLength(1);
    layout.change(second);
    release();
    await flushPromises();
    await flushPromises();
    expect(layout.layout.value).toEqual(second);
    await later();
    await flushPromises();
    expect(sent).toHaveLength(2);
    expect(JSON.parse(String(sent[1]?.body.value))).toEqual({ main: second });
    expect(layout.layout.value).toEqual(second);
  });

  it("goes back to the tiles' order, and the setting to its default once no dashboard has one", async () => {
    const sent = account({ main: MAIN });
    const layout = await dashboard("main");
    await layout.reset();
    expect(layout.layout.value).toEqual([]);
    expect(sent[0]?.body).toMatchObject({ key: "ui.dashboard", reset: true, user: "ada" });
  });

  it("keeps the other dashboards' layouts when one goes back, and forgets a change not yet stored", async () => {
    const sent = account({ main: MAIN, other: OTHER });
    const layout = await dashboard("main");
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await layout.reset();
    await later();
    await flushPromises();
    expect(sent).toHaveLength(1);
    expect(JSON.parse(String(sent[0]?.body.value))).toEqual({ other: OTHER });
  });

  it("is busy while it stores, and reads the settings again after", async () => {
    let release = () => {};
    const sent = account({ main: MAIN }, 0, new Promise<void>((resolve) => (release = resolve)));
    const layout = await dashboard("main");
    expect(layout.busy.value).toBe(false);
    const reads = sent.reads.count;
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    expect(layout.busy.value).toBe(true);
    release();
    await flushPromises();
    await flushPromises();
    expect(layout.busy.value).toBe(false);
    // One read for the version right before the write, one after it, as the cache was told.
    expect(sent.reads.count).toBe(reads + 2);
  });

  it("says why a layout could not be stored, and tries a refused one only once more", async () => {
    const failed = account({ main: MAIN }, 0, undefined, 507);
    const layout = await dashboard("main");
    layout.change([{ id: "a", x: 1, y: 0, w: 6, h: 2 }]);
    await later();
    await flushPromises();
    expect(failed).toHaveLength(1);
    expect(useFeedback().notes.at(-1)).toMatchObject({ text: "The disk is full.", kind: "danger" });
    expect(layout.busy.value).toBe(false);

    unmountAll();
    const conflicted = account({ main: MAIN }, 5);
    const again = await dashboard("main");
    await again.reset();
    expect(conflicted).toHaveLength(2);
    expect(useFeedback().notes.at(-1)?.kind).toBe("danger");
    expect(again.busy.value).toBe(false);
  });

  it("is not ready before the settings are read", async () => {
    let release = () => {};
    const hold = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get("/api/v1/set", async () => {
        await hold;
        return HttpResponse.json(settings(JSON.stringify({ main: MAIN }), 3));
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

  it("is read as layouts inside the grid or as none, whatever the setting holds", () => {
    fc.assert(
      fc.property(fc.oneof(fc.string(), fc.json()), (value) => {
        for (const places of Object.values(readLayouts(value))) {
          for (const one of places) {
            expect(one.id).not.toBe("");
            expect(one.w).toBeGreaterThanOrEqual(1);
            expect(one.w).toBeLessThanOrEqual(COLUMNS);
            expect(Math.min(one.x, one.y)).toBeGreaterThanOrEqual(0);
          }
        }
      }),
    );
  });

  it("gives every tile one place inside the grid, whatever was stored", () => {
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
    fc.assert(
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
