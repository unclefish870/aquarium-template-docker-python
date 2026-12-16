// @vitest-environment node
// The stylesheet (UI-06, UI-11, STK-06): Tabler with its Bootstrap on the tokens of ui.json, its parts and
// utilities, one prefix for the custom properties, the dark mode of the user and of the device, the program's own Sass
// without warnings.
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { afterAll, describe, expect, it } from "vitest";
import { NAVBAR_BREAKPOINTS, PREFIX, THEME_SWITCHES } from "../../build/styles.ts";
import { OPTIONAL, readTokens } from "../../build/tokens.ts";
import { build, FRONTEND, step, UI_JSON } from "./stylesheet.ts";

describe("styles", () => {
  const { css, warnings } = build();
  const tokens = readTokens(UI_JSON);

  it("builds the program's own Sass without a single warning", () => {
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

  it("sets Tabler's colors from ui.json, the dark ones in the dark color mode", () => {
    expect(css).toContain(`--color-accent: ${tokens.light["color-accent"]};`);
    expect(css).toContain("--bs-primary: var(--color-accent);");
    expect(css).toContain("--bs-primary-fg: var(--color-accent-text);");
    expect(css).toContain("--bs-body-bg: var(--color-background);");
    expect(css).toContain("--bs-focus-ring-color: var(--color-focus);");
    const dark = css.slice(css.indexOf("[data-bs-theme=dark] {\n  --color-text"));
    expect(dark).toContain(`--color-background: ${tokens.dark["color-background"]};`);
  });

  it("goes dark when the user chose it, or without a choice when the device is dark", () => {
    expect(css).toMatch(/\[data-bs-theme=dark\] \{\s+--color-text/);
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\s*\{\s*:root:not\(\[data-bs-theme=light\]\) \{\s*--color-text/,
    );
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\s*\{\s*:root:not\(\[data-bs-theme=light\]\) \{\s*color-scheme: dark;/,
    );
    expect(css).not.toMatch(/@media \(prefers-color-scheme: dark\)\s*\{\s*:root \{/);
    // BootstrapVueNext's sort icons follow the account's dark mode, and a dark device without the account's light.
    expect(css).toMatch(/\[data-bs-theme=dark\] \.table\.b-table[^{]*\[aria-sort=none\]/);
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\s*\{[^@]*:root:not\(\[data-bs-theme=light\]\) \.table\.b-table[^{]*\[aria-sort=none\]/,
    );
    expect(css).not.toMatch(/@media \(prefers-color-scheme: dark\)\s*\{\s*\.table\.b-table/);
  });

  it("writes the tokens as custom properties for the custom partials", () => {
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

  it("keeps the navbars of the breakpoints the frame uses, and no empty media query", () => {
    const expanding = new Set(
      [...css.matchAll(/\.navbar-expand(?:-([a-z]+))?\b/g)].map((m) => m[1] ?? ""),
    );
    expect(expanding).toEqual(new Set(["", ...NAVBAR_BREAKPOINTS]));
    expect(css).not.toMatch(/@media[^{]*\{\s*\}/);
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

  it("repeats a rule of the user's dark mode for a dark device, right after it", () => {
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

  it("lets a rule of a dark device follow the user: dark when it chose dark, light when it chose light", () => {
    expect(
      step(
        "@media (prefers-color-scheme: dark) { .t > th { color: red; } :root { --x: 1; } }",
      ).replace(/\s+/g, " "),
    ).toBe(
      "@media (prefers-color-scheme: dark) { :root:not([data-bs-theme=light]) .t > th { color: red; } " +
        ":root:not([data-bs-theme=light]) { --bs-x: 1; } } " +
        ":root[data-bs-theme=dark] .t > th { color: red; } :root[data-bs-theme=dark] { --bs-x: 1; }",
    );
    // The copies of the user's dark mode for the device stay as they are.
    expect(step("[data-bs-theme=dark] .b { color: red; }")).not.toContain(
      ":root[data-bs-theme=dark] :root",
    );
  });

  it("works out a derived property of the page again in each part with a color mode of its own", () => {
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

  it("removes the navbars of the breakpoints the frame does not use, and a media query left empty", () => {
    expect(
      step(
        "@media (width >= 768px) { .navbar-expand-md .nav { display: flex; } } " +
          ".navbar-expand-lg .nav, .navbar-expand-xl .nav { gap: 1px; } .navbar-expand .nav { gap: 2px; }",
      ).replace(/\s+/g, " "),
    ).toBe(".navbar-expand-lg .nav { gap: 1px; } .navbar-expand .nav { gap: 2px; }");
  });
});

describe("the frame's own tokens", () => {
  const { css } = build();
  const rule = (selector: string) => {
    const start = css.indexOf(`\n${selector} {`);
    return start < 0 ? "" : css.slice(start, css.indexOf("}", start));
  };

  // ui.json without the optional tokens, and with the icons' color, as a project may write it.
  const folder = mkdtempSync(join(tmpdir(), "ui-json-"));
  const shipped = JSON.parse(readFileSync(UI_JSON, "utf-8")) as {
    tokens: Record<string, string>;
    dark: Record<string, string>;
  };
  const without = (values: Record<string, string>) =>
    Object.fromEntries(Object.entries(values).filter(([name]) => !OPTIONAL.includes(name)));
  const write = (name: string, tokens: Record<string, string>, dark: Record<string, string>) => {
    const path = join(folder, name);
    writeFileSync(path, JSON.stringify({ schema_version: 1, tokens, dark }));
    return path;
  };
  const bare = build(
    "src/styles/site.scss",
    write("bare.json", without(shipped.tokens), without(shipped.dark)),
  ).css;
  const withIcons = build(
    "src/styles/site.scss",
    write("icons.json", { ...shipped.tokens, "color-icon": "#555555" }, shipped.dark),
  ).css;
  afterAll(() => rmSync(folder, { recursive: true }));

  it("gives the sidebar its colors from the tokens, in no color mode of its own", () => {
    const sidebar = rule(".navbar-vertical");
    expect(sidebar).toContain("--bs-navbar-bg: var(--color-sidebar-background, #262626);");
    expect(sidebar).toContain("--bs-navbar-active-bg: var(--color-sidebar-active-background,");
    expect(sidebar).toContain("--color-focus: var(--color-sidebar-focus, #6aa9e3);");
    expect(sidebar).toContain("--bs-focus-ring-color: var(--color-focus);");
    expect(sidebar).toContain("color-scheme: light;"); // the sample design's light gray sidebar in the light scheme
    expect(rule("[data-bs-theme=dark] .navbar-vertical")).toContain("color-scheme: dark;");
    expect(css).toMatch(
      /:root:not\(\[data-bs-theme=light\]\) \.navbar-vertical \{\s*color-scheme: dark;/,
    );
  });

  it("draws the sidebar's color and border behind it down to the end of the page, on a wide screen", () => {
    const strip =
      /@media \(width >= 992px\) \{\s*\.page:has\(> \.navbar-vertical\.navbar-expand-lg\)::before \{([^}]*)\}/.exec(
        css,
      )?.[1] ?? "";
    expect(strip).toContain("position: absolute;");
    expect(strip).toContain("width: var(--bs-sidebar-width);");
    expect(strip).toContain("background: var(--color-sidebar-background, #262626);");
    expect(strip).toMatch(
      /box-shadow: inset calc\(-1 \* var\(--bs-border-width\)\) 0 0 0 var\(--color-sidebar-border,/,
    );
  });

  it("fixes no part of the interface to one color mode, but the workbench's panes", () => {
    const fixed = readdirSync(resolve(FRONTEND, "src"), { recursive: true, encoding: "utf-8" })
      .filter((path) => path.endsWith(".vue") && !path.startsWith("workbench/"))
      .filter((path) =>
        /data-bs-theme=/.test(readFileSync(resolve(FRONTEND, "src", path), "utf-8")),
      );
    expect(fixed).toEqual([]);
  });

  it("takes the bar's surface and the headings' color and font from the tokens", () => {
    expect(rule(".app-header")).toContain(
      "--bs-glass-surface: var(--color-header-background, var(--color-surface));",
    );
    expect(rule(".app-menu.offcanvas")).toContain("--bs-glass-surface: var(--color-surface);");
    expect(css).toContain(
      "--bs-heading-color: var(--color-heading, light-dark(var(--bs-gray-900), var(--bs-white)));",
    );
    expect(css).toContain("--bs-heading-color: var(--color-heading, var(--color-text));");
    expect(css).toMatch(/h1, \.h1[^{]*\{[^}]*font-family: var\(--font-heading, var\(--font\)\);/);
  });

  it("keeps the sample design where ui.json leaves the optional tokens out", () => {
    for (const name of OPTIONAL) {
      expect(bare).not.toContain(`--${name}:`);
      expect(bare).not.toContain(`--bs-${name}`);
    }
    expect(bare).toContain("--bs-navbar-bg: var(--color-sidebar-background, #262626);");
    expect(bare).toContain(
      "--bs-navbar-color: var(--color-sidebar-text, color-mix(in oklab, var(--bs-white) 70%, transparent));",
    );
    expect(bare).toMatch(/\.navbar-vertical \{[^}]*color-scheme: dark;/);
  });

  it("colors the icons only with `color-icon`, never in buttons, badges, alerts, statuses or the sidebar", () => {
    expect(css).not.toContain("color: var(--color-icon)");
    expect(withIcons).toContain(
      ":where(.icon:not(.btn *, .badge *, .alert *, .status *, .navbar-vertical *)) {\n  color: var(--color-icon);",
    );
  });
});
