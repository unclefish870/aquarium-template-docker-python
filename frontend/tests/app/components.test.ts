// The template's components on Tabler's (STK-02): each says in words what its color shows (UI-14), and each renders
// Tabler's classes, so that the look comes from Tabler and the tokens.
import { readFileSync } from "node:fs";
import { Inbox, Play } from "@lucide/vue";
import { afterEach, describe, expect, it } from "vitest";
import AvatarStack from "../../src/components/AvatarStack.vue";
import EmptyState from "../../src/components/EmptyState.vue";
import InitialsAvatar from "../../src/components/InitialsAvatar.vue";
import KeyValueGrid from "../../src/components/KeyValueGrid.vue";
import StatCard from "../../src/components/StatCard.vue";
import StatusBadge from "../../src/components/StatusBadge.vue";
import StatusDot from "../../src/components/StatusDot.vue";
import StepsBar from "../../src/components/StepsBar.vue";
import TileCard from "../../src/components/TileCard.vue";
import TimelineList from "../../src/components/TimelineList.vue";
import { PALETTE_SIZE, paletteOf } from "../../src/components/tone";
import { mountPart, unmountAll } from "./mount";

afterEach(unmountAll);

describe("the status dot and badge", () => {
  it("names the state of a dot with a label and hides a dot without one", async () => {
    const named = await mountPart(StatusDot, { tone: "success", label: "Connected" });
    expect(named.classes()).toEqual(["status-dot", "status-success"]);
    expect(named.attributes()).toMatchObject({
      role: "img",
      "aria-label": "Connected",
      title: "Connected",
    });
    const plain = await mountPart(StatusDot, { tone: "danger", pulse: true });
    expect(plain.classes()).toContain("status-dot-animated");
    expect(plain.attributes("aria-hidden")).toBe("true");
    expect(plain.attributes("role")).toBeUndefined();
  });

  it("writes the state on a light shade, with a dot in front if asked", async () => {
    const badge = await mountPart(StatusBadge, { tone: "warning", label: "interrupted" });
    expect(badge.classes()).toEqual(["badge", "bg-warning-lt"]);
    expect(badge.text()).toBe("interrupted");
    expect(badge.find(".status-dot").exists()).toBe(false);
    const running = await mountPart(StatusBadge, {
      tone: "primary",
      label: "running",
      dot: true,
      pulse: true,
    });
    expect(running.find(".status-dot").classes()).toEqual([
      "status-dot",
      "status-primary",
      "status-dot-animated",
    ]);
  });
});

describe("the empty state", () => {
  it("shows the icon, what is missing, why, and the action", async () => {
    const wrapper = await mountPart(
      EmptyState,
      { title: "No job yet", subtitle: "Start one from the commands.", icon: Inbox },
      { slots: { action: '<button type="button" class="btn btn-primary">Start</button>' } },
    );
    expect(wrapper.classes()).toEqual(["empty"]);
    expect(wrapper.find(".empty-icon svg").attributes("aria-hidden")).toBe("true");
    expect(wrapper.find(".empty-title").text()).toBe("No job yet");
    expect(wrapper.find(".empty-subtitle").text()).toBe("Start one from the commands.");
    expect(wrapper.find(".empty-action button").text()).toBe("Start");
  });

  it("leaves out what it is not given", async () => {
    const wrapper = await mountPart(EmptyState, { title: "Nothing here" });
    expect(wrapper.findAll(".empty > *").map((part) => part.classes()[0])).toEqual(["empty-title"]);
  });
});

describe("the steps", () => {
  it("marks the current step and says which are done", async () => {
    const wrapper = await mountPart(StepsBar, {
      steps: ["User", "Password", "Done"],
      current: 1,
      label: "Setup",
      numbered: true,
    });
    expect(wrapper.element.tagName).toBe("OL");
    expect(wrapper.classes()).toEqual(["steps", "steps-counter"]);
    expect(wrapper.attributes("aria-label")).toBe("Setup");
    const items = wrapper.findAll(".step-item");
    expect(items.map((item) => item.attributes("aria-current"))).toEqual([
      undefined,
      "step",
      undefined,
    ]);
    expect(items[1]?.classes()).toContain("active");
    expect(items.map((item) => item.text())).toEqual(["User (done)", "Password", "Done"]);
  });

  it("marks every step done past the last one, upright if asked", async () => {
    const wrapper = await mountPart(StepsBar, {
      steps: ["One", "Two"],
      current: 2,
      label: "Restore",
      vertical: true,
    });
    expect(wrapper.classes()).toEqual(["steps", "steps-vertical"]);
    expect(wrapper.findAll(".active")).toHaveLength(0);
    expect(wrapper.findAll(".step-item .visually-hidden")).toHaveLength(2);
  });
});

describe("the timeline", () => {
  const entries = [
    {
      key: 2,
      title: "Job 7 finished",
      time: "2026-11-02T10:30:00Z",
      detail: "12 items",
      icon: Play,
      tone: "success",
    },
    { key: 1, title: "Job 7 started", time: "2026-11-02T10:00:00Z" },
  ] as const;

  it("shows each entry with its time for people and machines, and an icon in its color", async () => {
    const wrapper = await mountPart(TimelineList, { entries });
    const events = wrapper.findAll(".timeline-event");
    expect(events).toHaveLength(2);
    expect(events[0]?.find(".timeline-event-icon").classes()).toContain("bg-success-lt");
    expect(events[0]?.find(".timeline-event-icon svg").exists()).toBe(true);
    expect(events[1]?.find(".timeline-event-icon svg").exists()).toBe(false);
    const time = events[0]?.find("time");
    expect(time?.attributes("datetime")).toBe("2026-11-02T10:30:00Z");
    expect(time?.text()).toMatch(/Nov 2, 2026/u);
    expect(events[0]?.find(".h4").text()).toBe("Job 7 finished");
    expect(events[0]?.text()).toContain("12 items");
  });

  it("has no icons when simple", async () => {
    const wrapper = await mountPart(TimelineList, { entries, simple: true });
    expect(wrapper.classes()).toEqual(["timeline", "timeline-simple"]);
    expect(wrapper.find(".timeline-event-icon").exists()).toBe(false);
  });
});

describe("the key-value grid", () => {
  const items = [
    { key: "version", label: "Version", value: "1.0.0" },
    { key: "cores", label: "Cores", value: 4 },
  ];

  it("lists names and values as a description list", async () => {
    const wrapper = await mountPart(KeyValueGrid, { items });
    expect(wrapper.element.tagName).toBe("DL");
    expect(wrapper.findAll("dt.datagrid-title").map((name) => name.text())).toEqual([
      "Version",
      "Cores",
    ]);
    expect(wrapper.findAll("dd.datagrid-content").map((value) => value.text())).toEqual([
      "1.0.0",
      "4",
    ]);
  });

  it("puts a value of its own through the slot, one fact per line when horizontal", async () => {
    const wrapper = await mountPart(
      KeyValueGrid,
      { items, horizontal: true },
      { slots: { value: "<code>{{ params.item.key }}</code>" } },
    );
    expect(wrapper.classes()).toContain("datagrid-horizontal");
    expect(wrapper.findAll("dd code").map((value) => value.text())).toEqual(["version", "cores"]);
  });
});

describe("the tile card", () => {
  it("shows a colored edge, a ribbon, its title, content and footer", async () => {
    const wrapper = await mountPart(
      TileCard,
      { title: "Backups", status: "danger", statusSide: "start", ribbon: "new" },
      { slots: { default: "<p>None yet</p>", footer: "Made daily" } },
    );
    expect(wrapper.element.tagName).toBe("DIV");
    expect(wrapper.classes()).toEqual(["card"]);
    expect(wrapper.find(".card-status-start").classes()).toContain("bg-danger");
    expect(wrapper.find(".ribbon").text()).toBe("new");
    expect(wrapper.find(".card-title").text()).toBe("Backups");
    expect(wrapper.find(".card-body p:last-child").text()).toBe("None yet");
    expect(wrapper.find(".card-footer").text()).toBe("Made daily");
  });

  it("is a link to a view as a whole, with the edge along the top by default", async () => {
    const wrapper = await mountPart(
      TileCard,
      { status: "warning", to: { name: "jobs" } },
      { router: true },
    );
    expect(wrapper.element.tagName).toBe("A");
    expect(wrapper.attributes("href")).toBe("/app/jobs");
    expect(wrapper.classes()).toEqual(
      expect.arrayContaining(["card", "card-link", "card-link-pop"]),
    );
    expect(wrapper.find(".card-status-top").exists()).toBe(true);
  });
});

describe("the stat card", () => {
  it("shows what it counts, the figure as the language writes it, and what it means", async () => {
    const wrapper = await mountPart(StatCard, {
      label: "Jobs today",
      value: 1234.5,
      format: { maximumFractionDigits: 1 },
      hint: "3 failed",
      status: "warning",
    });
    expect(wrapper.find(".subheader").text()).toBe("Jobs today");
    expect(wrapper.find(".card-status-top").classes()).toContain("bg-warning");
    expect(wrapper.text()).toContain("3 failed");
    // Outside a browser Number-Flow writes its figure as markup, named for screen readers as in the browser.
    const figure = wrapper.find("number-flow-vue");
    expect(figure.html()).toContain('aria-label="1,234.5"');
  });

  it("writes each part of a hint of several parts on a line of its own", async () => {
    const wrapper = await mountPart(StatCard, {
      label: "Memory",
      value: 2284,
      hint: ["2,284 MB of 13,803 MB in use", "pressure 0 %"],
    });
    const lines = wrapper.findAll(".text-secondary > div").map((line) => line.text());
    expect(lines).toEqual(["2,284 MB of 13,803 MB in use", "pressure 0 %"]);
  });

  it("takes a chart and actions through slots", async () => {
    const wrapper = await mountPart(
      StatCard,
      { label: "CPU", value: 12, format: { style: "percent" } },
      { slots: { chart: '<div class="spark"></div>', actions: '<a href="#cpu">More</a>' } },
    );
    expect(wrapper.find(".card-body .spark").exists()).toBe(true);
    expect(wrapper.find(".ms-auto a").text()).toBe("More");
  });
});

describe("the avatars", () => {
  it("give the same name the same color of the palette", () => {
    const colors = ["ada", "grace", "linus", "margaret", "ken", "barbara"].map(paletteOf);
    expect(colors.every((color) => color >= 1 && color <= PALETTE_SIZE)).toBe(true);
    expect(new Set(colors).size).toBeGreaterThan(1);
    expect(paletteOf("ada")).toBe(paletteOf("ada"));
  });

  it("show the initials in Tabler's avatar, hidden from screen readers", async () => {
    const wrapper = await mountPart(InitialsAvatar, { name: "ada.lovelace", size: "md" });
    expect(wrapper.text()).toBe("AL");
    expect(wrapper.classes()).toEqual([
      "avatar",
      "avatar-rounded",
      "avatar-md",
      `avatar-palette-${paletteOf("ada.lovelace")}`,
    ]);
    expect(wrapper.attributes("aria-hidden")).toBe("true");
  });

  it("stack the first ones, count the rest and name everyone for screen readers", async () => {
    const names = ["ada", "grace", "linus", "ken", "barbara"];
    const wrapper = await mountPart(AvatarStack, { names, shown: 3 });
    expect(wrapper.classes()).toEqual(["avatar-list", "avatar-list-stacked"]);
    expect(wrapper.findAll(".avatar").map((avatar) => avatar.text())).toEqual([
      "A",
      "G",
      "L",
      "+2",
    ]);
    expect(wrapper.find(".visually-hidden").text()).toBe("ada, grace, linus, ken, barbara");
  });

  it("have a color for every color of the palette in ui.json", () => {
    const ui = JSON.parse(readFileSync("../config/frontend/ui.json", "utf-8")) as {
      tokens: object;
    };
    const palette = Object.keys(ui.tokens).filter((name) => name.startsWith("color-palette-"));
    expect(palette).toHaveLength(PALETTE_SIZE);
  });
});
