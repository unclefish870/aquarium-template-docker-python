// @vitest-environment node
// The stylesheet (UI-06, UI-11, STK-06): Tabler with its Bootstrap on the tokens of ui.json, its parts and
// utilities, one prefix for the custom properties, the dark mode of the account and of the device, the own Sass
// without warnings.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { PREFIX, THEME_SWITCHES } from "../../build/styles.ts";
import { readTokens } from "../../build/tokens.ts";
import { build, FRONTEND, step, UI_JSON } from "./stylesheet.ts";

describe("styles", () => {
  const { css, warnings } = build();
  const tokens = readTokens(UI_JSON);

  it("builds the own Sass without a single warning", () => {
    expect(warnings).toEqual([]);
  });

  it("loads Tabler's parts as Sass modules from the package, never its extra stylesheets or web fonts", () => {
    const entry = readFileSync(resolve(FRONTEND, "src/styles/_tabler.scss"), "utf-8");
    expect(entry).not.toContain("@import");
    const parts = [...entry.matchAll(/@forward "pkg:@tabler\/core\/scss\/([\w/-]+)"/g)].map(
      (m) => m[1],
    );
    expect(parts).toContain("bootstrap/root");
    expect(parts).toContain("layout/page");
    for (const banned of [
      "tabler",
      "core",
      "fonts/webfonts",
      "tabler-vendors",
      "tabler-themes",
      "vendor/",
    ]) {
      expect(
        parts.filter((part) => part === banned || part?.startsWith(banned)),
        banned,
      ).toEqual([]);
    }
    expect(css).not.toContain("fonts.googleapis.com");
  });

  it("keeps the template's parts of Tabler and leaves the unused ones out", () => {
    for (const kept of [
      ".page-header {",
      ".navbar-vertical",
      ".status-dot {",
      ".empty {",
      ".steps {",
      ".card-table",
    ]) {
      expect(css).toContain(kept);
    }
    for (const left of [
      ".carousel",
      ".chat",
      ".btn-facebook",
      ".flag",
      ".payment",
      ".datepicker",
    ]) {
      expect(css).not.toContain(`${left} {`);
    }
  });

  it("sets Tabler's colours from ui.json, the dark ones in the dark colour mode", () => {
    expect(css).toContain(`--color-accent: ${tokens.light["color-accent"]};`);
    expect(css).toContain("--bs-primary: var(--color-accent);");
    expect(css).toContain("--bs-primary-fg: var(--color-accent-text);");
    expect(css).toContain("--bs-body-bg: var(--color-background);");
    expect(css).toContain("--bs-focus-ring-color: var(--color-focus);");
    const dark = css.slice(css.indexOf("[data-bs-theme=dark] {\n  --color-text"));
    expect(dark).toContain(`--color-background: ${tokens.dark["color-background"]};`);
  });

  it("goes dark when the account chose it, or without a choice when the device is dark", () => {
    expect(css).toMatch(/\[data-bs-theme=dark\] \{\s+--color-text/);
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\s*\{\s*:root:not\(\[data-bs-theme=light\]\) \{\s*--color-text/,
    );
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\s*\{\s*:root:not\(\[data-bs-theme=light\]\) \{\s*color-scheme: dark;/,
    );
    expect(css).not.toMatch(/@media \(prefers-color-scheme: dark\)\s*\{\s*:root \{/);
    // BootstrapVueNext's sort icons, written for a dark device only, follow the account too.
    expect(css).toMatch(/:root\[data-bs-theme=dark\] \.table\.b-table[^{]*\[aria-sort=none\]/);
    expect(css).not.toMatch(/@media \(prefers-color-scheme: dark\)\s*\{\s*\.table\.b-table/);
  });

  it("writes the tokens as custom properties for the own partials", () => {
    expect(css).toContain(`--color-text: ${tokens.light["color-text"]};`);
    expect(css).toContain(`--radius-sm: ${tokens.light["radius-sm"]};`);
  });

  it("gives every custom property but the tokens the one prefix", () => {
    const names = new Set([...css.matchAll(/(--[\w-]+)\s*:/g)].map((match) => match[1] ?? ""));
    const own = [...names].filter((name) => !name.startsWith(PREFIX));
    expect(own.sort()).toEqual(
      Object.keys(tokens.light)
        .map((name) => `--${name}`)
        .sort(),
    );
    const read = new Set([...css.matchAll(/var\((--[\w-]+)/g)].map((match) => match[1] ?? ""));
    expect(
      [...read].filter((name) => !name.startsWith(PREFIX) && !(name.slice(2) in tokens.light)),
    ).toEqual([]);
  });

  it("leaves Tabler's theme switches out", () => {
    expect(css).not.toMatch(THEME_SWITCHES);
  });

  it("keeps utility classes for spacing, alignment and the grid only", () => {
    for (const kept of [".d-flex", ".mt-3", ".gap-2", ".justify-content-between", ".text-center"]) {
      expect(css).toContain(`${kept} {`);
    }
    for (const left of [
      ".w-100",
      ".shadow",
      ".rounded",
      ".border",
      ".fw-bold",
      ".position-absolute",
    ]) {
      expect(css).not.toContain(`${left} {`);
    }
  });
});

describe("the step on the CSS", () => {
  it("prefixes custom properties where they are set and read, but not the tokens", () => {
    expect(
      step(":root { --gap: 1px; --space: 2px; margin: var(--gap) var(--space) var(--bs-x, 0); }"),
    ).toBe(
      ":root { --bs-gap: 1px; --space: 2px; margin: var(--bs-gap) var(--space) var(--bs-x, 0); }",
    );
    expect(step("@property --angle { syntax: '<angle>'; }")).toContain("@property --bs-angle");
  });

  it("repeats a rule of the account's dark mode for a dark device, right after it", () => {
    expect(
      step(".a, [data-bs-theme=dark] .b { color: red; } .c { color: blue; }").replace(/\s+/g, " "),
    ).toBe(
      ".a, [data-bs-theme=dark] .b { color: red; }@media (prefers-color-scheme: dark) " +
        "{:root:not([data-bs-theme=light]) .b { color: red; } } .c { color: blue; }",
    );
    expect(step('.navbar[data-bs-theme="dark"] { color: red; }')).not.toContain(
      "prefers-color-scheme",
    );
  });

  it("lets a rule of a dark device follow the account: dark when it chose dark, light when it chose light", () => {
    expect(
      step(
        "@media (prefers-color-scheme: dark) { .t > th { color: red; } :root { --x: 1; } }",
      ).replace(/\s+/g, " "),
    ).toBe(
      "@media (prefers-color-scheme: dark) { :root:not([data-bs-theme=light]) .t > th { color: red; } " +
        ":root:not([data-bs-theme=light]) { --bs-x: 1; } } " +
        ":root[data-bs-theme=dark] .t > th { color: red; } :root[data-bs-theme=dark] { --bs-x: 1; }",
    );
    // The copies of the account's dark mode for the device stay as they are.
    expect(step("[data-bs-theme=dark] .b { color: red; }")).not.toContain(
      ":root[data-bs-theme=dark] :root",
    );
  });

  it("works out a derived property of the page again in each part with a colour mode of its own", () => {
    expect(
      step(
        ":root, :host { --fg: var(--body-color); --gap: 1px; color: var(--fg); } " +
          "[data-bs-theme=dark] { --dark-only: var(--x); } :root { --dark-only: var(--y); } " +
          "@media (min-width: 1px) { :root { --wide: var(--z); } }",
      ).replace(/\s+/g, " "),
    ).toBe(
      ":root, :host { --bs-fg: var(--bs-body-color); --bs-gap: 1px; color: var(--bs-fg); }" +
        "[data-bs-theme] { --bs-fg: var(--bs-body-color); } " +
        "[data-bs-theme=dark] { --bs-dark-only: var(--bs-x); } " +
        "@media (prefers-color-scheme: dark) { :root:not([data-bs-theme=light]) { --bs-dark-only: var(--bs-x); } } " +
        ":root { --bs-dark-only: var(--bs-y); } " +
        "@media (min-width: 1px) { :root { --bs-wide: var(--bs-z); } }",
    );
  });

  it("removes Tabler's theme switches, and a rule that has nothing else", () => {
    expect(step(".theme-dark, [data-bs-theme=dark] { color: red; }")).toContain(
      "[data-bs-theme=dark] { color: red; }",
    );
    expect(
      step('html[data-bs-navbar-theme="dark"] .navbar { color: red; } .x { color: blue; }'),
    ).toBe(".x { color: blue; }");
  });
});
