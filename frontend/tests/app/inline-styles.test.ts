// The two inline styles the content security policy allows by their hash (SEC-08): Number-Flow's stylesheet in the
// shadow DOM of a rolling figure, and the style element of the autocomplete's list. A package update that changes
// either text fails here, before a browser blocks it.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { styles } from "@number-flow/vue";
import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeAll, expect, it } from "vitest";
import ComboBox from "../../src/components/ComboBox.vue";
import { mountPart, unmountAll } from "./mount";

beforeAll(() => {
  Element.prototype.scrollIntoView = () => undefined;
});
afterEach(unmountAll);

const POLICY = readFileSync("../src/app/entrypoints/web/protection.py", "utf-8");
const allowed = [
  ...(POLICY.match(/INLINE_STYLES = \(([^)]*)\)/u)?.[1] ?? "").matchAll(/'sha256-[^']+'/gu),
].map((found) => found[0]);

const hash = (text: string) =>
  `'sha256-${createHash("sha256").update(text, "utf8").digest("base64")}'`;

it("names exactly the two hashes", () => {
  expect(allowed).toHaveLength(2);
});

it("allows the stylesheet Number-Flow puts into the shadow DOM in the browser", () => {
  // The last of Number-Flow's styles is the one its element writes; the others are for rendering on a server.
  expect(allowed).toContain(hash(styles[2]));
});

it("allows the style element of the autocomplete's list", async () => {
  const wrapper = await mountPart(ComboBox, { options: [{ value: "a", text: "A" }] });
  await wrapper.find("button").trigger("click");
  await flushPromises();
  const style = document.querySelector("[data-reka-combobox-viewport] + style");
  expect(style?.textContent).toContain("scrollbar-width");
  expect(allowed).toContain(hash(style?.textContent ?? ""));
});
