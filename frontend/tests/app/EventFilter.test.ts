// The event filter: by text and level, without a server round trip.
import { describe, expect, it } from "vitest";
import { added } from "../../src/app/events";
import EventFilter from "../../src/components/EventFilter.vue";
import { EVENTS } from "../server";
import { mountPart } from "./mount";

const entries = added(undefined, EVENTS).entries;

describe("the event filter", () => {
  it("shows every event, newest first, with its fields", async () => {
    const wrapper = await mountPart(EventFilter, { events: entries });
    const rows = wrapper.findAll("tbody tr");
    expect(rows.map((row) => row.find("code").text())).toEqual([
      "command_failed",
      "request_rejected",
      "login_failed",
    ]);
    expect(rows[1]?.text()).toContain("reason=host");
    expect(wrapper.find("[role=status]").text()).toBe("3 of 3 events shown");
  });

  it("filters by words in the event, the error ID and the fields", async () => {
    const wrapper = await mountPart(EventFilter, { events: entries });
    await wrapper.find("input[type=search]").setValue("E-1A2B");
    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    await wrapper.find("input[type=search]").setValue("nothing like it");
    expect(wrapper.text()).toContain("No event matches the filter.");
  });

  it("hides a level and shows it again", async () => {
    const wrapper = await mountPart(EventFilter, { events: entries });
    const warning = wrapper
      .findAll("input[type=checkbox]")
      .find((box) => box.element.id.endsWith("-warning"));
    await warning?.setValue(false);
    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    await warning?.setValue(true);
    expect(wrapper.findAll("tbody tr")).toHaveLength(3);
  });

  it("says when there is no event", async () => {
    const wrapper = await mountPart(EventFilter, { events: [] });
    expect(wrapper.text()).toContain("No warnings, errors or job events stored.");
  });
});
