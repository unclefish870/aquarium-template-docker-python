import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";
import App from "../../src/app/App.vue";
import { createAppRouter } from "../../src/app/router";
import { useEventsStore } from "../../src/app/store";
import { answerWith, EVENTS, TEXTS } from "../fixtures";

afterEach(() => {
  vi.unstubAllGlobals();
});

async function app(path: string, admin = true) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const router = createAppRouter("/app/", admin, createMemoryHistory("/app/"));
  await router.push(path);
  const wrapper = mount(App, {
    props: { base: "/app/", source: "/api/v1/events", texts: TEXTS, admin, development: false },
    global: { plugins: [pinia, router] },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("the app", () => {
  it("shows the overview from the shared store", async () => {
    vi.stubGlobal("fetch", answerWith(EVENTS));
    const { wrapper } = await app("/");
    expect(wrapper.find("h2").text()).toBe("Overview");
    expect(wrapper.findAll("li").map((item) => item.text())).toEqual(["error: 1", "warning: 2"]);
    expect(wrapper.text()).toContain("command_failed");
  });

  it("switches to the events without loading them again", async () => {
    const fetch = vi.fn(answerWith(EVENTS));
    vi.stubGlobal("fetch", fetch);
    const { wrapper, router } = await app("/");
    await wrapper.findAll("nav a")[1]?.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.name).toBe("events");
    expect(wrapper.find("h2").text()).toBe("Events");
    expect(wrapper.findAll("tbody tr")).toHaveLength(3);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("marks the current view in its navigation", async () => {
    vi.stubGlobal("fetch", answerWith(EVENTS));
    const { wrapper } = await app("/events");
    expect(wrapper.find("nav a[aria-current=page]").text()).toBe("Events");
  });

  it("sends an unknown address to the overview", async () => {
    vi.stubGlobal("fetch", answerWith(EVENTS));
    const { router } = await app("/no/such/view");
    expect(router.currentRoute.value.name).toBe("overview");
  });

  it("says when the events cannot be loaded, and loads them again on request", async () => {
    vi.stubGlobal("fetch", answerWith("redirect"));
    const { wrapper } = await app("/");
    expect(wrapper.find("[role=alert]").exists()).toBe(true);
    vi.stubGlobal("fetch", answerWith(EVENTS));
    await wrapper.find("[role=alert] button").trigger("click");
    await flushPromises();
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
    expect(wrapper.find("h2").text()).toBe("Overview");
  });

  it("keeps the view while it loads again, so that the focus stays", async () => {
    vi.stubGlobal("fetch", answerWith(EVENTS));
    const { wrapper } = await app("/");
    vi.stubGlobal("fetch", () => new Promise(() => undefined));
    void useEventsStore().load();
    await flushPromises();
    expect(wrapper.find("h2").text()).toBe("Overview");
    expect(wrapper.find("[aria-busy=true]").exists()).toBe(true);
  });

  it("reloads the events with its button", async () => {
    const fetch = vi.fn(answerWith([]));
    vi.stubGlobal("fetch", fetch);
    const { wrapper } = await app("/");
    expect(wrapper.text()).toContain("No warnings or errors since the start.");
    fetch.mockImplementation(answerWith(EVENTS));
    await wrapper.find("button").trigger("click");
    await flushPromises();
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(fetch).toHaveBeenLastCalledWith("/api/v1/events", expect.anything());
    expect(wrapper.text()).toContain("command_failed");
  });
});
