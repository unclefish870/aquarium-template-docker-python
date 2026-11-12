// @vitest-environment node
// motion-v under the CSP (SEC-08, STK-02): it moves elements through the CSSOM, which the CSP allows, except in two
// places that add a <style> element: AnimatePresence with mode "popLayout" and AnimateView. No source uses them.
import { readdirSync, readFileSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { FRONTEND } from "./stylesheet.ts";

const SOURCES = resolve(FRONTEND, "src");
const STYLE_WAYS = /popLayout|pop-layout|AnimateView/;

function sources(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    if (entry.isDirectory()) {
      return sources(path);
    }
    return /\.(?:ts|vue)$/.test(entry.name) ? [path] : [];
  });
}

describe("motion-v", () => {
  it("is never used in a way that adds a <style> element", () => {
    const using = sources(SOURCES).filter(
      (path) =>
        !path.endsWith("components/motion.ts") && STYLE_WAYS.test(readFileSync(path, "utf-8")),
    );
    expect(using.map((path) => relative(SOURCES, path))).toEqual([]);
  });
});
