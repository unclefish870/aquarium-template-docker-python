// Panes side by side (block panes): every splitter named after the panes it divides, with its value; the arrow keys
// move it and the sizes stay in the browser under the split's name; a narrow screen stacks the panes without
// splitters. Dragging with the pointer is splitpanes' and is checked in a real browser (Playwright).
import type { VueWrapper } from "@vue/test-utils";
import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import PaneSplit from "../../src/panes/PaneSplit.vue";
import { mountPart, unmountAll } from "../app/mount";

function screen(wide: boolean): void {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: wide,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

afterEach(() => {
  unmountAll();
  vi.unstubAllGlobals();
  localStorage.clear();
});

const PANES = [
  { id: "list", label: "Names", size: 30, min: 20, max: 70 },
  { id: "detail", label: "Details", min: 30 },
];

async function split(): Promise<VueWrapper> {
  const wrapper = (await mountPart(
    PaneSplit,
    { name: "test", panes: PANES },
    {
      slots: { list: "<p>the list</p>", detail: "<p>the detail</p>" },
    },
  )) as VueWrapper;
  await flushPromises();
  return wrapper;
}

describe("the panes", () => {
  it("side by side have a named splitter with its value, and named regions", async () => {
    screen(true);
    const wrapper = await split();
    const splitter = wrapper.get(".splitpanes__splitter");
    expect(splitter.attributes()).toMatchObject({
      role: "separator",
      tabindex: "0",
      "aria-label": "Between Names and Details",
      "aria-valuenow": "30",
      "aria-valuemin": "20",
      "aria-valuemax": "70",
    });
    const regions = wrapper
      .findAll("[role=region]")
      .map((region) => region.attributes("aria-label"));
    expect(regions).toEqual(["Names", "Details"]);
    expect(wrapper.text()).toContain("the list");
  });

  it("move by the arrow keys and keep their sizes in the browser", async () => {
    screen(true);
    const wrapper = await split();
    await wrapper.get(".splitpanes__splitter").trigger("keydown", { key: "ArrowRight" });
    await flushPromises();
    expect(JSON.parse(localStorage.getItem("aquarium.panes.test") ?? "{}")).toEqual({
      list: 35,
      detail: 65,
    });
    expect(wrapper.get(".splitpanes__splitter").attributes("aria-valuenow")).toBe("35");
    unmountAll();
    const again = await split();
    expect(again.get(".splitpanes__splitter").attributes("aria-valuenow")).toBe("35");
  });

  it("are stacked on a narrow screen, without splitters", async () => {
    screen(false);
    const wrapper = await split();
    expect(wrapper.find(".splitpanes__splitter").exists()).toBe(false);
    expect(wrapper.findAll("section").map((pane) => pane.attributes("aria-label"))).toEqual([
      "Names",
      "Details",
    ]);
    expect(wrapper.text()).toContain("the detail");
  });
});
