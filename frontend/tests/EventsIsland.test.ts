import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import EventsIsland from "../src/components/EventsIsland.vue";
import { answerWith, EVENTS, TEXTS } from "./fixtures";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("EventsIsland", () => {
  it("loads the events from its source, then filters them", async () => {
    const fetch = vi.fn(answerWith(EVENTS));
    vi.stubGlobal("fetch", fetch);
    const wrapper = mount(EventsIsland, { props: { source: "/api/events", texts: TEXTS } });
    expect(wrapper.text()).toBe("Loading the events …");
    await flushPromises();
    expect(fetch).toHaveBeenCalledWith(
      "/api/events",
      expect.objectContaining({ redirect: "error" }),
    );
    expect(wrapper.findAll("tbody tr")).toHaveLength(3);
  });

  it("says when the events cannot be loaded", async () => {
    vi.stubGlobal("fetch", answerWith("redirect"));
    const wrapper = mount(EventsIsland, { props: { source: "/api/events", texts: TEXTS } });
    await flushPromises();
    expect(wrapper.find("[role=alert]").text()).toBe("The events could not be loaded.");
  });

  it("treats an HTTP error as a failure", async () => {
    vi.stubGlobal("fetch", async () => new Response("", { status: 500 }));
    const wrapper = mount(EventsIsland, { props: { source: "/api/events", texts: TEXTS } });
    await flushPromises();
    expect(wrapper.find("[role=alert]").exists()).toBe(true);
  });
});
