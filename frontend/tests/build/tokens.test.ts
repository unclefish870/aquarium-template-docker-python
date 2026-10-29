// @vitest-environment node
// The tokens of ui.json for the build (UI-11): checked as the program's start check does, written as Sass.
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { checkTokens, readTokens, TokenError, tokensModule } from "../../build/tokens.ts";

const UI_JSON = resolve(import.meta.dirname, "../../../config/frontend/ui.json");

describe("tokens", () => {
  it("reads the shipped ui.json with light and dark colours", () => {
    const tokens = readTokens(UI_JSON);
    expect(tokens.light["color-background"]).toBe("#ffffff");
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
  ])("refuses an invalid ui.json: %j", (content, detail) => {
    expect(() => checkTokens("ui.json", content)).toThrow(TokenError);
    expect(() => checkTokens("ui.json", content)).toThrow(detail);
  });

  it("keeps values without surrounding spaces", () => {
    expect(
      checkTokens("ui.json", { schema_version: 1, tokens: { space: " 1rem " } }).light.space,
    ).toBe("1rem");
  });
});
