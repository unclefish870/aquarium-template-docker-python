// The list the user puts in order (block sortable): by keyboard alone with the handle as a toggle button, every step
// announced; Escape puts the entry back, leaving the handle puts it down. Dragging with the pointer is SortableJS's
// and is checked in a real browser (Playwright).
import type { VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { type Component, nextTick } from "vue";
import SortableList from "../../src/sortable/SortableList.vue";
import { mountPart, unmountAll } from "../app/mount";

afterEach(unmountAll);

interface Entry {
  id: number;
  name: string;
}

const ENTRIES: Entry[] = [
  { id: 1, name: "Alpha" },
  { id: 2, name: "Beta" },
  { id: 3, name: "Gamma" },
];

async function list(): Promise<VueWrapper> {
  // The parent's v-model: an update comes back as the new value; the handler runs only after mounting.
  const wrapper: VueWrapper = (await mountPart(SortableList as unknown as Component, {
    modelValue: [...ENTRIES],
    "onUpdate:modelValue": (value: Entry[]) => wrapper.setProps({ modelValue: value }),
    label: "Order",
    name: (entry: Entry) => entry.name,
    itemKey: (entry: Entry) => entry.id,
  })) as VueWrapper;
  return wrapper;
}

const order = (wrapper: VueWrapper) =>
  wrapper.findAll(".sortable-handle").map((handle) => handle.attributes("aria-label"));
const said = (wrapper: VueWrapper) => wrapper.get("[aria-live=assertive]").text();

async function press(wrapper: VueWrapper, name: string, key: string): Promise<void> {
  await wrapper.get(`[aria-label="Move ${name}"]`).trigger("keydown", { key });
  await nextTick();
}

describe("the sortable list", () => {
  it("is a named list with a handle per entry that says how to use it", async () => {
    const wrapper = await list();
    expect(wrapper.get("ul").attributes("aria-label")).toBe("Order");
    expect(order(wrapper)).toEqual(["Move Alpha", "Move Beta", "Move Gamma"]);
    const handle = wrapper.get(".sortable-handle");
    expect(handle.attributes("aria-pressed")).toBe("false");
    const how = wrapper.get(`#${handle.attributes("aria-describedby")}`);
    expect(how.text()).toContain("arrow keys");
  });

  it("picks an entry up, moves it with the arrow keys and puts it down, announcing every step", async () => {
    const wrapper = await list();
    const beta = wrapper.get('[aria-label="Move Beta"]');
    await beta.trigger("click");
    expect(beta.attributes("aria-pressed")).toBe("true");
    expect(said(wrapper)).toBe("Beta picked up, position 2 of 3.");
    await press(wrapper, "Beta", "ArrowUp");
    expect(order(wrapper)).toEqual(["Move Beta", "Move Alpha", "Move Gamma"]);
    expect(said(wrapper)).toBe("Beta at position 1 of 3.");
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Move Beta");
    await press(wrapper, "Beta", "ArrowUp");
    expect(order(wrapper)[0]).toBe("Move Beta");
    await press(wrapper, "Beta", "End");
    expect(order(wrapper)).toEqual(["Move Alpha", "Move Gamma", "Move Beta"]);
    await wrapper.get('[aria-label="Move Beta"]').trigger("click");
    expect(said(wrapper)).toBe("Beta put down at position 3 of 3.");
    expect(wrapper.emitted("moved")).toEqual([[ENTRIES[1], 1, 2]]);
    expect(wrapper.get('[aria-label="Move Beta"]').attributes("aria-pressed")).toBe("false");
  });

  it("moves nothing with the arrow keys while no entry is picked up", async () => {
    const wrapper = await list();
    await press(wrapper, "Alpha", "ArrowDown");
    expect(order(wrapper)).toEqual(["Move Alpha", "Move Beta", "Move Gamma"]);
    expect(said(wrapper)).toBe("");
  });

  it("puts the entry back where it was on Escape", async () => {
    const wrapper = await list();
    await wrapper.get('[aria-label="Move Alpha"]').trigger("click");
    await press(wrapper, "Alpha", "ArrowDown");
    await press(wrapper, "Alpha", "ArrowDown");
    expect(order(wrapper)[2]).toBe("Move Alpha");
    await press(wrapper, "Alpha", "Escape");
    expect(order(wrapper)).toEqual(["Move Alpha", "Move Beta", "Move Gamma"]);
    expect(said(wrapper)).toBe("Move cancelled, Alpha back at position 1 of 3.");
    expect(wrapper.emitted("moved")).toBeUndefined();
  });

  it("puts the entry down where it is when the focus leaves its handle", async () => {
    const wrapper = await list();
    await wrapper.get('[aria-label="Move Gamma"]').trigger("click");
    await press(wrapper, "Gamma", "Home");
    await wrapper.get('[aria-label="Move Gamma"]').trigger("blur");
    expect(said(wrapper)).toBe("Gamma put down at position 1 of 3.");
    expect(wrapper.emitted("moved")).toEqual([[ENTRIES[2], 2, 0]]);
  });
});
