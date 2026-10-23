import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import EventFilter from "../src/components/EventFilter.vue";
import { EVENTS, TEXTS } from "./fixtures";

function filter(events = EVENTS) {
  return mount(EventFilter, { props: { events, texts: TEXTS } });
}

function rows(wrapper: ReturnType<typeof filter>): string[] {
  return wrapper.findAll("tbody tr").map((row) => row.find("code").text());
}

describe("EventFilter", () => {
  it("shows every event and counts the levels", () => {
    const wrapper = filter();
    expect(rows(wrapper)).toEqual(["command_failed", "request_rejected", "login_failed"]);
    expect(wrapper.findAll("fieldset label").map((label) => label.text())).toEqual([
      "error (1)",
      "warning (2)",
    ]);
    expect(wrapper.find("[role=status]").text()).toBe("3 of 3 events shown");
  });

  it("filters by text in event, error ID and details, ignoring case", async () => {
    const wrapper = filter();
    await wrapper.find("input[type=search]").setValue("HOST");
    expect(rows(wrapper)).toEqual(["request_rejected"]);
    await wrapper.find("input[type=search]").setValue("e-1a2b");
    expect(rows(wrapper)).toEqual(["command_failed"]);
    expect(wrapper.find("[role=status]").text()).toBe("1 of 3 events shown");
  });

  it("hides a level and shows it again", async () => {
    const wrapper = filter();
    const warning = wrapper.findAll("input[type=checkbox]")[1];
    await warning?.setValue(false);
    expect(rows(wrapper)).toEqual(["command_failed"]);
    await warning?.setValue(true);
    expect(rows(wrapper)).toHaveLength(3);
  });

  it("says when nothing matches", async () => {
    const wrapper = filter();
    await wrapper.find("input[type=search]").setValue("nothing like this");
    expect(wrapper.find("table").exists()).toBe(false);
    expect(wrapper.text()).toContain("No event matches the filter.");
  });

  it("says when there are no events", () => {
    const wrapper = filter([]);
    expect(wrapper.find("form").exists()).toBe(false);
    expect(wrapper.text()).toBe("No warnings or errors since the start.");
  });

  it("labels every field", () => {
    const wrapper = filter();
    for (const input of wrapper.findAll("input")) {
      expect(wrapper.find(`label[for="${input.attributes("id")}"]`).exists()).toBe(true);
    }
  });
});
