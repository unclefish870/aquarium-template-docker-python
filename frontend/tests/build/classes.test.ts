// @vitest-environment node
// The classes of the interface (UI-06): every class a Vue component or a Django page writes exists in the stylesheet,
// Tabler's component classes stand only in the Vue component that wraps them (STK-02), and Tabler's dependency
// @popperjs/core is never imported (STK-07). A class from plain Bootstrap that the stylesheet lacks, or one made up,
// fails here instead of silently doing nothing.
import { readdirSync, readFileSync } from "node:fs";
import { relative, resolve } from "node:path";
import postcss from "postcss";
import { describe, expect, it } from "vitest";
import { build, FRONTEND } from "./stylesheet.ts";

const ROOT = resolve(FRONTEND, "..");
const SOURCES = resolve(FRONTEND, "src");
const PAGES = resolve(ROOT, "src/app/entrypoints/web/templates");

// Tabler's component classes and the Vue components that may write them; every other component and view uses those.
const WRAPPED: readonly { classes: RegExp; components: readonly string[] }[] = [
  { classes: /^page-(header|pretitle|title)$/, components: ["app/frame/PageHeader.vue"] },
  {
    classes: /^status(-.+)?$/,
    components: ["components/StatusDot.vue", "components/StatusBadge.vue"],
  },
  { classes: /^empty(-.+)?$/, components: ["components/EmptyState.vue"] },
  { classes: /^steps?(-.+)?$/, components: ["components/StepsBar.vue"] },
  { classes: /^timeline(-.+)?$/, components: ["components/TimelineList.vue"] },
  { classes: /^datagrid(-.+)?$/, components: ["components/KeyValueGrid.vue"] },
  {
    classes: /^(card-status-.+|card-link(-.+)?|ribbon(-.+)?)$/,
    components: ["components/TileCard.vue"],
  },
  {
    classes: /^avatar(-.+)?$/,
    components: ["components/InitialsAvatar.vue", "components/AvatarStack.vue"],
  },
  {
    classes: /^(bg|text)-[a-z]+-lt$/,
    components: ["components/StatusBadge.vue", "components/TimelineList.vue"],
  },
  { classes: /^tag(-(?!list$).+)?$/, components: ["components/ComboBox.vue"] },
];

function files(folder: string, extension: string): string[] {
  return readdirSync(folder, { recursive: true, encoding: "utf-8" })
    .filter((name) => name.endsWith(extension))
    .map((name) => resolve(folder, name));
}

function classesOfTheStylesheet(css: string): Set<string> {
  const names = new Set<string>();
  postcss.parse(css).walkRules((rule) => {
    for (const match of rule.selector.matchAll(/\.(-?[_a-z][\w-]*)/gi)) {
      names.add(match[1] ?? "");
    }
  });
  return names;
}

// The classes a Vue component's template names: static `class`, and in a `:class` binding the keys of an object and
// the strings of an array or the whole binding. A name built at runtime (`bg-${tone}-lt`) is left out; the
// component's test covers it.
function classesOfAComponent(source: string): string[] {
  const template = source.slice(source.indexOf("<template>"), source.lastIndexOf("</template>"));
  const names: string[] = [];
  for (const match of template.matchAll(/(?<![:\w-])class="([^"]*)"/g)) {
    names.push(...words(match[1] ?? ""));
  }
  for (const match of template.matchAll(/:class="([^"]*)"/g)) {
    const binding = (match[1] ?? "").replace(/`[^`]*`/g, "``");
    const items = /(?:^\s*|[[{,]\s*)(?:'([^']*)'\s*(?=[:,\]]|$)|([a-z][\w-]*)\s*(?=:))/g;
    for (const item of binding.matchAll(items)) {
      names.push(...words(item[1] ?? item[2] ?? ""));
    }
  }
  return names;
}

// The classes of a Django page: `class` without what the template language fills in; a name it completes
// (`swatch-{{ name }}`) is left out.
function classesOfAPage(source: string): string[] {
  return [
    ...source.matchAll(
      /\bclass="((?:\{%(?:[^%]|%(?!\}))*%\}|\{\{(?:[^}]|\}(?!\}))*\}\}|[^"{]|\{(?![%{]))*)"/g,
    ),
  ].flatMap((match) =>
    words((match[1] ?? "").replace(/\{%.*?%\}/g, " ").replace(/\{\{.*?\}\}/g, "{}")),
  );
}

// The root class of a custom component may be its name alone, without a style (UI-06): `theme-switch` in
// ThemeSwitch.vue. Tests and the browser checks find the component by it.
function isTheName(found: string, component: string): boolean {
  const base =
    component
      .split("/")
      .at(-1)
      ?.replace(/\.vue$/, "") ?? "";
  return found === base.replace(/(?<=.)([A-Z])/g, "-$1").toLowerCase();
}

function words(text: string): string[] {
  return text.split(/\s+/).filter((name) => /^-?[_a-z][\w-]*$/i.test(name));
}

describe("the classes of the interface", () => {
  const known = classesOfTheStylesheet(build().css);
  // The stylesheets of the workbench and of building blocks, which their components import.
  const blocks = [
    "src/workbench/workbench.scss",
    "src/api-docs/swagger.scss", // aquarium:block external-access
    "src/charts/charts.scss",
    "src/dashboard/dashboard.scss", // aquarium:block dashboard
    "src/logview/logview.scss",
    "src/panes/panes.scss", // aquarium:block panes
    "src/sortable/sortable.scss", // aquarium:block sortable
  ];
  for (const block of blocks) {
    for (const name of classesOfTheStylesheet(build(block).css)) {
      known.add(name);
    }
  }
  const components = files(SOURCES, ".vue").map((path) => ({
    name: relative(SOURCES, path),
    classes: classesOfAComponent(readFileSync(path, "utf-8")),
  }));

  it("exist in the stylesheet, in every Vue component", () => {
    const missing = components.flatMap(({ name, classes }) =>
      classes
        .filter((found) => !known.has(found) && !isTheName(found, name))
        .map((found) => `${name}: ${found}`),
    );
    expect(missing).toEqual([]);
  });

  it("exist in the stylesheet, on every Django page", () => {
    const missing = files(PAGES, ".html").flatMap((path) =>
      classesOfAPage(readFileSync(path, "utf-8"))
        .filter((found) => !known.has(found))
        .map((found) => `${relative(PAGES, path)}: ${found}`),
    );
    expect(missing).toEqual([]);
  });

  it("of Tabler's components stand only in the Vue component that wraps them", () => {
    const misplaced = components.flatMap(({ name, classes }) =>
      classes
        .filter((found) =>
          WRAPPED.some((rule) => rule.classes.test(found) && !rule.components.includes(name)),
        )
        .map((found) => `${name}: ${found}`),
    );
    expect(misplaced).toEqual([]);
  });

  it("are found in a template, a binding and a Django page", () => {
    expect(
      classesOfAComponent(
        `<template><div class="a b" :class="{ c: x, 'd-e': y === 'no' }"><i :class="['f', z, \`g-\${w ?? 'no'}\`]" /></div></template>`,
      ),
    ).toEqual(["a", "b", "c", "d-e", "f"]);
    expect(classesOfAPage(`<p class="g{% if x == "y" %} h{% endif %} i-{{ z }}">`)).toEqual([
      "g",
      "h",
    ]);
    expect(isTheName("theme-switch", "app/ThemeSwitch.vue")).toBe(true);
  });
});

describe("Tabler's dependency @popperjs/core", () => {
  it("is never imported", () => {
    const importing = [...files(SOURCES, ".ts"), ...files(SOURCES, ".vue")].filter((path) =>
      readFileSync(path, "utf-8").includes("@popperjs/core"),
    );
    expect(importing.map((path) => relative(SOURCES, path))).toEqual([]);
  });
});
