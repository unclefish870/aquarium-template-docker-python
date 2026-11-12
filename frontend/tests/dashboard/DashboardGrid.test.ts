// The arrangeable dashboard (block dashboard): a named list of tiles, each with a handle that is a toggle button for
// the keyboard; the arrow keys move a tile picked up, with Shift they resize it, Escape puts it back, and every step
// is announced and reported as the places of all tiles. Dragging with the pointer is GridStack's and is checked in a
// real browser (Playwright).
import type { VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import DashboardGrid from "../../src/dashboard/DashboardGrid.vue";
import type { Place, Tile } from "../../src/dashboard/layout";
import { mountPart, unmountAll } from "../app/mount";

// A wide screen: the grid has its twelve columns to arrange.
beforeEach(() => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: true,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
});
afterEach(() => {
  unmountAll();
  vi.unstubAllGlobals();
});

const TILES: Tile[] = [
  { id: "jobs", title: "Jobs", w: 6, h: 2, minW: 2, minH: 2 },
  { id: "memory", title: "Memory", w: 6, h: 2, minW: 2, minH: 2 },
];

async function grid(layout: Place[] = []) {
  const changes: Place[][] = [];
  const wrapper = (await mountPart(DashboardGrid, {
    label: "Figures",
    tiles: TILES,
    layout,
    onChange: (places: Place[]) => changes.push(places),
  })) as VueWrapper;
  return { wrapper, changes };
}

const said = (wrapper: VueWrapper) => wrapper.get("[aria-live=assertive]").text();
const handle = (wrapper: VueWrapper, name: string) =>
  wrapper.get(`[aria-label="Move or resize ${name}"]`);

async function press(
  wrapper: VueWrapper,
  name: string,
  key: string,
  shiftKey = false,
): Promise<void> {
  await handle(wrapper, name).trigger("keydown", { key, shiftKey });
  await nextTick();
}

describe("the dashboard", () => {
  it("is a named list of tiles, each a titled card with a handle that says how to use it", async () => {
    const { wrapper } = await grid();
    expect(wrapper.get("[role=list]").attributes("aria-label")).toBe("Figures");
    expect(wrapper.findAll("[role=listitem]")).toHaveLength(2);
    expect(wrapper.findAll(".card-title").map((title) => title.text())).toEqual(["Jobs", "Memory"]);
    const first = handle(wrapper, "Jobs");
    expect(first.attributes("aria-pressed")).toBe("false");
    const how = wrapper.get(`#${first.attributes("aria-describedby")}`);
    expect(how.text()).toContain("arrow keys");
  });

  it("starts from the stored layout, the frames in the order they show, for the keyboard", async () => {
    const { wrapper } = await grid([{ id: "memory", x: 0, y: 0, w: 12, h: 2 }]);
    const frames = wrapper.findAll(".grid-stack-item");
    expect(frames.map((frame) => frame.attributes("gs-id"))).toEqual(["memory", "jobs"]);
    expect(frames[0]?.attributes()).toMatchObject({ "gs-x": "0", "gs-y": "0", "gs-w": "12" });
    expect(frames[1]?.attributes()).toMatchObject({ "gs-x": "0", "gs-y": "2", "gs-w": "6" });
  });

  it("moves and resizes a tile by keyboard, announces every step and reports the places", async () => {
    const { wrapper, changes } = await grid();
    await press(wrapper, "Jobs", " ");
    expect(said(wrapper)).toBe("");
    await handle(wrapper, "Jobs").trigger("click");
    expect(handle(wrapper, "Jobs").attributes("aria-pressed")).toBe("true");
    expect(said(wrapper)).toBe("Jobs picked up, column 1, row 1, 6 by 2 cells.");
    await press(wrapper, "Jobs", "ArrowDown");
    expect(said(wrapper)).toMatch(/^Jobs at column 1, row \d\.$/);
    await press(wrapper, "Jobs", "ArrowRight", true);
    expect(said(wrapper)).toBe("Jobs is 7 by 2 cells.");
    expect(changes.length).toBeGreaterThan(0);
    expect(changes.at(-1)?.find((place) => place.id === "jobs")?.w).toBe(7);
    await handle(wrapper, "Jobs").trigger("click");
    expect(handle(wrapper, "Jobs").attributes("aria-pressed")).toBe("false");
    expect(said(wrapper)).toMatch(/^Jobs put down at column 1, row \d\.$/);
  });

  it("puts a tile back where it was with Escape, and down where it is when the handle loses the focus", async () => {
    const { wrapper } = await grid();
    await handle(wrapper, "Memory").trigger("click");
    await press(wrapper, "Memory", "ArrowLeft");
    await press(wrapper, "Memory", "Escape");
    expect(said(wrapper)).toBe("Move cancelled, Memory back at column 7, row 1.");
    expect(handle(wrapper, "Memory").attributes("aria-pressed")).toBe("false");
    await handle(wrapper, "Memory").trigger("click");
    await handle(wrapper, "Memory").trigger("blur");
    expect(handle(wrapper, "Memory").attributes("aria-pressed")).toBe("false");
    expect(said(wrapper)).toBe("Memory put down at column 7, row 1.");
  });

  it("does not shrink a tile below its least size", async () => {
    const { wrapper } = await grid();
    await handle(wrapper, "Jobs").trigger("click");
    for (let step = 0; step < 5; step += 1) {
      await press(wrapper, "Jobs", "ArrowLeft", true);
    }
    expect(said(wrapper)).toBe("Jobs is 2 by 2 cells.");
  });
});
