// The workbench (UI-12): the server's tokens and contrast pairs from its address, APCA beside WCAG (UI-14), demo data
// that stays the same, the texts of every section, group and level, a section for every row of the purpose table's
// interface part (STK-02), and the view with its sections, panes and search.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { workbench } from "../../src/api/generated";
import { apca, level } from "../../src/workbench/data";
import { demo, REFERENCE } from "../../src/workbench/demo";
import { GROUPS, SECTIONS, WITHOUT_SECTION } from "../../src/workbench/sections";
import { mountApp, typeInto, unmountAll } from "../app/mount";
import { server, TEXTS } from "../server";

const DATA = {
  schema_version: 1,
  tokens: [
    { name: "color-text", light: "#182433", dark: "#e5e7eb" },
    { name: "space", light: "1rem", dark: null },
  ],
  contrasts: [
    {
      foreground: "color-text",
      background: "color-background",
      scheme: "light",
      ratio: 15.2,
      minimum: 4.5,
      front: "#182433",
      back: "#f6f8fb",
      sufficient: true,
    },
  ],
};

/** The server's answer at the workbench's address, as web/api.py gives it in development mode. */
function answer(body: Record<string, unknown>, status = 200): void {
  server.use(http.get("/api/v1/workbench", () => HttpResponse.json(body, { status })));
}

afterEach(unmountAll);

const ROOT = resolve(import.meta.dirname, "../../..");
const SOURCES = resolve(ROOT, "frontend/src");

/** The rows of one part of the purpose table (STK-02): the first column and the kind. */
function purposeRows(part: string): { purpose: string; kind: string }[] {
  const text = readFileSync(
    resolve(ROOT, ".agents/skills/aquarium-stack/references/rules-stack.md"),
    "utf8",
  );
  const rule = text.split("\n## STK-02 ")[1]?.split("\n## ")[0] ?? "";
  const table = rule.split(`\n**${part}**\n`)[1]?.split("\n**")[0] ?? "";
  return table
    .split("\n")
    .filter(
      (line) =>
        line.startsWith("| ") && !line.startsWith("| Purpose ") && !line.startsWith("| --- "),
    )
    .map((line) => {
      const cells = line.split("|").map((cell) => cell.trim());
      return { purpose: cells[1] ?? "", kind: cells.at(-2) ?? "" };
    });
}

describe("the workbench's data", () => {
  it("comes from the API", async () => {
    answer(DATA);
    await expect(workbench()).resolves.toEqual(DATA);
  });

  it("fails outside development mode", async () => {
    answer({}, 404);
    await expect(workbench()).rejects.toThrow();
  });

  it("measures APCA for dark on light and light on dark, without the sign", () => {
    expect(apca("#000000", "#ffffff")).toBeCloseTo(106.04, 1);
    expect(apca("#ffffff", "#000000")).toBeCloseTo(107.88, 1);
    expect(apca("#777777", "#777777")).toBe(0);
  });

  it.each([
    [95, "preferred"],
    [90, "preferred"],
    [89.9, "body"],
    [75, "body"],
    [60, "content"],
    [45, "large"],
    [30, "spot"],
    [29.9, "low"],
    [0, "low"],
  ])("names the level of Lc %s", (lc, name) => {
    expect(level(lc)).toBe(name);
  });
});

describe("the demo data", () => {
  it("is the same for the same language and seed, and lies before the reference date", () => {
    const first = demo("en", 7).person.fullName();
    expect(demo("en", 7).person.fullName()).toBe(first);
    // aquarium:begin language de
    expect(demo("de", 7).person.fullName()).toBe(demo("de", 7).person.fullName());
    expect(demo("de", 7).person.fullName()).not.toBe(first);
    // aquarium:end language de
    expect(demo("en", 3).date.recent().getTime()).toBeLessThanOrEqual(REFERENCE.getTime());
  });
});

describe("the sections", () => {
  const texts = TEXTS.texts;

  it("have unique ids, a known group, a title and a rule of use", () => {
    const ids = SECTIONS.map((section) => section.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const section of SECTIONS) {
      expect(GROUPS).toContain(section.group);
      expect(texts[`vue.workbench.section.${section.id}.title`], section.id).toBeDefined();
      expect(texts[`vue.workbench.section.${section.id}.rule`], section.id).toBeDefined();
    }
  });

  it("show every row of the purpose table's interface part, or name it as one without a section", () => {
    const interfaceRows = purposeRows("Interface");
    expect(interfaceRows.length).toBeGreaterThan(30);
    const known = [...purposeRows("Operation and backend"), ...interfaceRows].map(
      (row) => row.purpose,
    );
    for (const section of SECTIONS) {
      expect(known, section.id).toContain(section.purpose);
    }
    for (const purpose of WITHOUT_SECTION) {
      expect(known, purpose).toContain(purpose);
    }
    for (const row of interfaceRows) {
      const block = /building block `([^`]+)`/.exec(row.kind)?.[1];
      if (block !== undefined && !existsSync(resolve(SOURCES, block))) {
        continue; // a building block the program does not have
      }
      const shown = SECTIONS.filter((section) => section.purpose === row.purpose);
      if (WITHOUT_SECTION.includes(row.purpose)) {
        expect(shown, row.purpose).toEqual([]);
        continue;
      }
      expect(shown.length, row.purpose).toBeGreaterThan(0);
      for (const section of shown) {
        expect(section.block, section.id).toBe(block);
      }
    }
  });

  it("name every group and every level", () => {
    for (const group of GROUPS) {
      expect(texts[`vue.workbench.group.${group}`], group).toBeDefined();
    }
    for (const name of ["preferred", "body", "content", "large", "spot", "low"]) {
      expect(texts[`vue.workbench.level.${name}`], name).toBeDefined();
    }
  });
});

describe("the view", () => {
  it("shows every section with the server's tokens and contrasts, and examples in both schemes", async () => {
    answer(DATA);
    const { wrapper } = await mountApp("/styleguide");
    await flushPromises();
    expect(wrapper.find("h1").text()).toBe("Workbench");
    const sections = wrapper.findAll("section.card[id]").map((section) => section.attributes("id"));
    expect(sections).toEqual(SECTIONS.map((section) => section.id));
    expect(wrapper.find("#tokens").text()).toContain("--color-text");
    const contrast = wrapper.find("#contrast").text();
    expect(contrast).toContain("15.2:1 (at least 4.5:1)");
    expect(contrast).toMatch(/Lc 98 · any text/);
    const panes = wrapper
      .findAll("#buttons .workbench-pane")
      .map((pane) => pane.attributes("data-bs-theme"));
    expect(panes).toEqual(["light", "dark"]);
    expect(wrapper.find("nav a[href='#contrast']").text()).toBe("Contrast");
  });

  it("says that the server's data is missing", async () => {
    answer({}, 404);
    const { wrapper } = await mountApp("/styleguide");
    await flushPromises();
    expect(wrapper.find("#tokens").text()).toContain("gave no tokens");
    expect(wrapper.find("#contrast").text()).toContain("gave no tokens");
  });

  it("narrows the sections to those with every word of the search", async () => {
    answer(DATA);
    const { wrapper } = await mountApp("/styleguide");
    await flushPromises();
    const search = wrapper.find<HTMLInputElement>("input[type=search]").element;
    typeInto(search, "bbutton");
    await flushPromises();
    expect(wrapper.findAll("section.card[id]").map((section) => section.attributes("id"))).toEqual([
      "buttons",
    ]);
    typeInto(search, "no such words");
    await flushPromises();
    expect(wrapper.findAll("section.card[id]")).toHaveLength(0);
    expect(wrapper.findAll("[role=status]").map((found) => found.text())).toContain(
      "No section has these words.",
    );
  });
});
