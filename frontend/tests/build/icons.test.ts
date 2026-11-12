// @vitest-environment node
// icons.svg (UI-03): one symbol per Lucide icon a page template names.
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { iconNames, sprite } from "../../build/icons.ts";

describe("icons", () => {
  it("finds every icon the templates name, in every folder, each once", () => {
    const templates = mkdtempSync(join(tmpdir(), "templates-"));
    mkdirSync(join(templates, "pages", "parts"), { recursive: true });
    writeFileSync(
      join(templates, "pages", "a.html"),
      `{% icon "x" %} {%icon 'check'%} {% t "icon" %}`,
    );
    writeFileSync(join(templates, "pages", "parts", "b.html"), `{% icon "check" %}`);
    writeFileSync(join(templates, "pages", "c.txt"), `{% icon "ignored" %}`);
    expect(iconNames(templates)).toEqual(["check", "x"]);
  });

  it("draws each as a symbol with Lucide's attributes", async () => {
    const svg = await sprite(["check", "circle-check"]);
    expect(svg).toMatch(/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg">/);
    expect(svg).toContain(
      '<symbol id="check" viewBox="0 0 24 24" fill="none" stroke="currentColor"',
    );
    expect(svg).toContain('<path d="M20 6 9 17l-5-5"/></symbol>');
    expect(svg).toContain('<symbol id="circle-check"');
    expect(svg).not.toContain("key=");
  });

  it("of the program's own templates all exist in Lucide", async () => {
    const templates = resolve(import.meta.dirname, "../../../src/app/entrypoints/web/templates");
    const names = iconNames(templates);
    expect(names.length).toBeGreaterThan(0);
    await expect(sprite(names)).resolves.toContain(`<symbol id="${names[0]}"`);
  });

  it("stops the build at a name Lucide does not have", async () => {
    await expect(sprite(["no-such-icon"])).rejects.toThrow('Lucide has no icon "no-such-icon"');
    await expect(sprite(["../../package"])).rejects.toThrow("is no icon name");
  });
});
