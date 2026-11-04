// The parts of the app's frame (UI-05): the head of a view, the foot with the version, the side panel with the views
// on a narrow screen.
import { afterEach, describe, expect, it } from "vitest";
import AppFooter from "../../src/app/frame/AppFooter.vue";
import PageHeader from "../../src/app/frame/PageHeader.vue";
import { mountApp, mountPart, shown, unmountAll } from "./mount";

afterEach(unmountAll);

describe("the head of a view", () => {
  it("shows the title as the page's heading, the line above it and the actions as a button list", async () => {
    const wrapper = await mountPart(
      PageHeader,
      { title: "Jobs", pretitle: "Overview" },
      { slots: { actions: "<button>New</button>" }, router: true },
    );
    expect(wrapper.find("h1.page-title").text()).toBe("Jobs");
    expect(wrapper.find(".page-pretitle").text()).toBe("Overview");
    expect(wrapper.find(".btn-list button").text()).toBe("New");
  });

  it("leaves out what it is not given", async () => {
    const wrapper = await mountPart(PageHeader, { title: "Jobs" }, { router: true });
    expect(wrapper.find(".page-pretitle").exists()).toBe(false);
    expect(wrapper.find(".btn-list").exists()).toBe(false);
    expect(wrapper.find("a").exists()).toBe(false); // no way back outside the administration
  });

  it("leads back to the administration from each of its views", async () => {
    const { wrapper } = await mountApp("/admin/users");
    const back = wrapper.find(".page-header a");
    expect([back.text(), back.attributes("href")]).toEqual([
      "Back to the administration",
      "/app/admin",
    ]);
    const active = wrapper.findAll(".navbar-nav .nav-link.active").map((link) => link.text());
    expect(active).toEqual(["Administration"]);
  });
});

describe("the foot of a view", () => {
  it("names the program and its version", async () => {
    const wrapper = await mountPart(AppFooter, { program: "aquarium", version: "1.2.3" });
    expect(wrapper.find("footer").text()).toBe("aquarium · Version 1.2.3");
  });
});

describe("the side panel of a narrow screen", () => {
  it("is there only once the menu button asks for it", async () => {
    const { wrapper } = await mountApp("/");
    expect(document.querySelector(".app-menu")).toBeNull();
    await wrapper.find("button[aria-label=Menu]").trigger("click");
    // jsdom ends no transition; the browser test sees it open and close (tests/browser/test_interface.py).
    await shown(".app-menu");
  });
});
