// @vitest-environment node
// The tokens of ui.json for the build (UI-11): checked as the program's start check does, written as Sass.
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import {
  checkTokens,
  OPTIONAL,
  readTokens,
  scheme,
  TokenError,
  tokensModule,
} from "../../build/tokens.ts";

const UI_JSON = resolve(import.meta.dirname, "../../../config/frontend/ui.json");

describe("tokens", () => {
  it("reads the shipped ui.json with light and dark colours", () => {
    const tokens = readTokens(UI_JSON);
    expect(tokens.light["color-background"]).toBe("#fafafa");
    expect(Object.keys(tokens.dark).every((name) => name.startsWith("color-"))).toBe(true);
    for (const group of ["radius-sm", "shadow", "duration", "blur"]) {
      expect(tokens.light).toHaveProperty(group);
    }
  });

  it("writes every token as a variable, and each colour of the dark scheme", () => {
    const module = tokensModule({
      light: { "color-text": "#000000", "color-ok": "#00ff00", font: "system-ui, sans-serif" },
      dark: { "color-text": "#eeeeee" },
    });
    expect(module).toContain("$color-text: (#000000);");
    expect(module).toContain("$font: (system-ui, sans-serif);");
    expect(module).toContain("$dark-color-text: (#eeeeee);");
    // without a dark value the light one holds in the dark scheme
    expect(module).toContain("$dark-color-ok: (#00ff00);");
    expect(module).not.toContain("$dark-font");
    expect(module).toContain('$light: (\n  "color-text": (#000000),');
  });

  it.each([
    [{ schema_version: 2, tokens: {} }, "schema_version must be 1"],
    [{ schema_version: 1, tokens: [] }, "tokens must be an object"],
    [{ schema_version: 1, tokens: { Space: "1rem" } }, "tokens.Space is no valid name"],
    [
      { schema_version: 1, tokens: { space: "1rem; } a { b" } },
      "tokens.space is no valid CSS value",
    ],
    [{ schema_version: 1, tokens: { space: " " } }, "tokens.space is no valid CSS value"],
    [{ schema_version: 1, tokens: { space: 1 } }, "tokens.space is no valid CSS value"],
    [{ schema_version: 1, tokens: { "color-text": "red" } }, "must be a color as #rrggbb"],
    [
      { schema_version: 1, tokens: { space: "1rem" }, dark: { space: "2rem" } },
      "dark.space names no color token",
    ],
    [{ schema_version: 1, tokens: {}, dark: { "color-text": "#000000" } }, "names no color token"],
    [
      { schema_version: 1, tokens: { "color-sidebar-background": "#f5f5f5" } },
      "the sidebar's colors come all or none; missing: color-sidebar-text",
    ],
  ])("refuses an invalid ui.json: %j", (content, detail) => {
    expect(() => checkTokens("ui.json", content)).toThrow(TokenError);
    expect(() => checkTokens("ui.json", content)).toThrow(detail);
  });

  it("tells a dark background from a light one, as WCAG's luminance does", () => {
    expect(scheme("#262626")).toBe("dark");
    expect(scheme("#757575")).toBe("dark");
    expect(scheme("#767676")).toBe("light");
    expect(scheme("#ffffff")).toBe("light");
    expect(scheme(undefined)).toBe("dark");
  });

  it("writes the sidebar's scheme in each colour scheme, dark without its own background", () => {
    const sample = tokensModule({
      light: { "color-surface": "#ffffff" },
      dark: { "color-surface": "#262626" },
    });
    expect(sample).toContain("$sidebar-scheme: dark;");
    expect(sample).toContain("$dark-sidebar-scheme: dark;");
    const own = tokensModule({
      light: { "color-surface": "#ffffff", "color-sidebar-background": "#f0f0f0" },
      dark: { "color-sidebar-background": "#1a1a1a" },
    });
    expect(own).toContain("$sidebar-scheme: light;");
    expect(own).toContain("$dark-sidebar-scheme: dark;");
  });

  it("ships every optional token but the icons' colour, each in both schemes where it is a colour", () => {
    const tokens = readTokens(UI_JSON);
    for (const name of OPTIONAL.filter((name) => name !== "color-icon")) {
      expect(tokens.light).toHaveProperty(name);
      if (name.startsWith("color-")) {
        expect(tokens.dark).toHaveProperty(name);
      }
    }
    expect(tokens.light).not.toHaveProperty("color-icon");
  });

  it("keeps values without surrounding spaces", () => {
    expect(
      checkTokens("ui.json", { schema_version: 1, tokens: { space: " 1rem " } }).light.space,
    ).toBe("1rem");
  });
});
