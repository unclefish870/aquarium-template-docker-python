// The combo box: BootstrapVueNext's autocomplete with Fuse.js, the program's texts and Tabler's tags as chips.
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import ComboBox from "../../src/components/ComboBox.vue";
import { mountPart, shown, unmountAll } from "./mount";

// The list scrolls its highlighted option into view, which jsdom cannot.
beforeAll(() => {
  Element.prototype.scrollIntoView = () => undefined;
});
afterEach(unmountAll);

const options = [
  { value: "debug", text: "Debug" },
  { value: "info", text: "Information" },
  { value: "warning", text: "Warning" },
  { value: "error", text: "Error", disabled: true },
];

async function mountBox(props: Record<string, unknown> = {}) {
  const chosen: unknown[] = [];
  const wrapper = await mountPart(ComboBox, {
    options,
    id: "level",
    "onUpdate:modelValue": (value: unknown) => chosen.push(value),
    ...props,
  });
  return { wrapper, chosen };
}

// The list opens over a popper, which places it after an animation frame: the tests wait for what they expect.
const listed = () =>
  [...document.querySelectorAll("[role=option]")].map((option) => option.textContent?.trim());

describe("the combo box", () => {
  it("is a combobox field with the given id and a button in the program's words", async () => {
    const { wrapper } = await mountBox({ placeholder: "Choose a level" });
    const field = wrapper.find("input");
    expect(field.attributes()).toMatchObject({
      id: "level",
      role: "combobox",
      placeholder: "Choose a level",
    });
    expect(field.attributes("aria-expanded")).toBe("false");
    const toggle = wrapper.find("button");
    expect(toggle.attributes("aria-label")).toBe("Show the options");
    expect(toggle.attributes("aria-haspopup")).toBe("listbox");
    expect(field.classes()).not.toContain("is-invalid");
    expect(field.attributes("aria-invalid")).toBeUndefined();
    expect(wrapper.find(".b-autocomplete-clear").exists()).toBe(false);
  });

  it("narrows the options while one types, a slip of the finger included", async () => {
    const { wrapper } = await mountBox();
    await wrapper.find("button").trigger("click");
    await vi.waitFor(() => expect(listed()).toEqual(["Debug", "Information", "Warning", "Error"]));
    expect(wrapper.find("input").attributes("aria-expanded")).toBe("true");
    expect(document.querySelector("[role=option][data-disabled]")?.textContent?.trim()).toBe(
      "Error",
    );
    await wrapper.find("input").setValue("warnig");
    await vi.waitFor(() => expect(listed()).toEqual(["Warning"]));
    await wrapper.find("input").setValue("zzz");
    await shown(".b-autocomplete-empty", "Nothing matches.");
    expect(listed()).toEqual([]);
  });

  it("takes one value from a click on an option", async () => {
    const { wrapper, chosen } = await mountBox();
    await wrapper.find("input").setValue("info");
    (await shown("[role=option]", "Information")).click();
    await vi.waitFor(() => expect(chosen).toEqual(["info"]));
  });

  it("shows several values as chips, each with a button that removes it", async () => {
    const { wrapper, chosen } = await mountBox({
      multiple: true,
      modelValue: ["debug", "warning"],
    });
    const chips = wrapper.findAll(".tag");
    expect(chips.map((chip) => chip.text())).toEqual(["Debug", "Warning"]);
    const remove = chips[1]?.find("button.btn-close");
    expect(remove?.attributes("aria-label")).toBe("Remove Warning");
    await remove?.trigger("click");
    expect(chosen).toEqual([["debug"]]);
  });

  it("marks the last chip at the first Backspace in the empty field and removes it at the second", async () => {
    const { wrapper, chosen } = await mountBox({
      multiple: true,
      modelValue: ["debug", "warning"],
    });
    const field = wrapper.find("input");
    await field.trigger("keydown", { key: "Backspace" });
    expect(wrapper.findAll(".tag")[1]?.classes()).toContain("b-autocomplete-tag-pending-delete");
    await field.trigger("keydown", { key: "Backspace" });
    expect(chosen).toEqual([["debug"]]);
  });

  it("can be disabled and marked invalid", async () => {
    const { wrapper } = await mountBox({ disabled: true, state: false });
    expect(wrapper.find("input").attributes("disabled")).toBeDefined();
    expect(wrapper.find("input").attributes("aria-invalid")).toBe("true");
    expect(wrapper.find("button").attributes("disabled")).toBeDefined();
  });
});
