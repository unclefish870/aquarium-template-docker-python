// @vitest-environment node
// The stylesheet (UI-06, UI-11): Bootstrap on the tokens of ui.json, its parts and utilities, the own Sass without
// warnings.
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { compile } from "sass";
import { describe, expect, it } from "vitest";
import { BOOTSTRAP_PARTS, bootstrapModule, sassOptions, UTILITIES } from "../../build/styles.ts";
import { readTokens } from "../../build/tokens.ts";

const FRONTEND = resolve(import.meta.dirname, "../..");
const UI_JSON = resolve(FRONTEND, "../config/frontend/ui.json");
const BOOTSTRAP = resolve(FRONTEND, "node_modules/bootstrap/scss");

function build(): { css: string; warnings: string[] } {
  const warnings: string[] = [];
  const result = compile(resolve(FRONTEND, "src/styles/site.scss"), {
    ...sassOptions(UI_JSON, BOOTSTRAP),
    logger: { warn: (message) => warnings.push(message) },
  });
  return { css: result.css, warnings };
}

describe("styles", () => {
  it("imports only parts Bootstrap has, its functions first and its utilities last", () => {
    for (const part of BOOTSTRAP_PARTS) {
      const [folder, name] = part.includes("/") ? part.split("/") : ["", part];
      expect(existsSync(resolve(BOOTSTRAP, folder ?? "", `_${name}.scss`)), part).toBe(true);
    }
    expect(BOOTSTRAP_PARTS[0]).toBe("functions");
    expect(BOOTSTRAP_PARTS.at(-1)).toBe("utilities/api");
    expect(bootstrapModule()).toContain(
      '@import "utilities";\n$utilities: map-get-multiple($utilities, ("align"',
    );
  });

  const { css, warnings } = build();
  const tokens = readTokens(UI_JSON);

  it("builds the own Sass without a single warning", () => {
    expect(warnings).toEqual([]);
  });

  it("sets Bootstrap's colours from ui.json, the dark ones in the dark colour mode", () => {
    expect(css).toContain(`--bs-primary: ${tokens.light["color-accent"]};`);
    expect(css).toContain(`--bs-body-bg: ${tokens.light["color-background"]};`);
    const dark = css.slice(css.indexOf("@media (prefers-color-scheme: dark)"));
    expect(dark).toContain(`--bs-body-bg: ${tokens.dark["color-background"]};`);
    expect(css).toMatch(new RegExp(`--bs-primary: ${tokens.dark["color-accent"]};`));
  });

  it("goes dark when the account chose it, or without a choice when the device is dark", () => {
    expect(css).toContain(
      `[data-bs-theme=dark] {\n  color-scheme: dark;\n  --bs-body-color: ${tokens.dark["color-text"]};`,
    );
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\) \{\s+:root:not\(\[data-bs-theme=light\]\) \{\s+color-scheme: dark;/,
    );
    expect(css).toContain(":root:not([data-bs-theme=light]) .form-select {");
    expect(css).not.toMatch(/@media \(prefers-color-scheme: dark\) \{\s+:root \{/);
  });

  it("writes the tokens as custom properties for the own partials", () => {
    expect(css).toContain(`--color-text: ${tokens.light["color-text"]};`);
    expect(css).toContain(`--radius-sm: ${tokens.light["radius-sm"]};`);
    expect(css).toContain(".swatch-color-accent {");
    expect(css).not.toContain(".swatch-space");
  });

  it("puts the text colour of ui.json on the accent, and the focus colour into the focus ring", () => {
    const button = (text: string | undefined, accent: string | undefined) =>
      new RegExp(`\\.btn-primary \\{\\s+--bs-btn-color: ${text};\\s+--bs-btn-bg: ${accent};`);
    expect(css).toMatch(button(tokens.light["color-accent-text"], tokens.light["color-accent"]));
    const dark = css.slice(
      css.lastIndexOf("@media (prefers-color-scheme: dark)", css.lastIndexOf(".btn-primary {")),
    );
    expect(dark).toMatch(button(tokens.dark["color-accent-text"], tokens.dark["color-accent"]));
    expect(css).toContain(
      `--bs-btn-focus-box-shadow: 0 0 0 ${tokens.light.outline} var(--color-focus);`,
    );
  });

  it("keeps utility classes for spacing, alignment and the grid only", () => {
    expect(UTILITIES).toContain("margin");
    for (const kept of [".d-flex", ".mt-3", ".gap-2", ".justify-content-between", ".text-center"]) {
      expect(css).toContain(`${kept} {`);
    }
    for (const left of [
      ".w-100",
      ".bg-primary",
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
