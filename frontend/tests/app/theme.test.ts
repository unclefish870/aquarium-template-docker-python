// The account's theme on the page and in the colour of the browser's frame (UI-11, block installable-app).
import { afterEach, describe, expect, it } from "vitest";
import { applyTheme } from "../../src/app/theme";

const root = document.documentElement;

function frameColours(): HTMLMetaElement[] {
  document.head.innerHTML =
    '<meta name="theme-color" content="#fafafa" media="(prefers-color-scheme: light)">' +
    '<meta name="theme-color" content="#171717" media="(prefers-color-scheme: dark)">';
  return [...document.head.querySelectorAll<HTMLMetaElement>("meta")];
}

describe("the theme", () => {
  afterEach(() => {
    document.head.innerHTML = "";
    root.style.removeProperty("--color-background");
    delete root.dataset.bsTheme;
  });

  it("puts the account's choice on <html>, and nothing without one", () => {
    applyTheme("dark");
    expect(root.dataset.bsTheme).toBe("dark");
    applyTheme("system");
    expect(root.dataset.bsTheme).toBeUndefined();
  });

  it("gives the browser's frame the chosen background, and the device's ones back without a choice", () => {
    const metas = frameColours();
    root.style.setProperty("--color-background", "#123456");
    applyTheme("light");
    expect(metas.map((meta) => meta.content)).toEqual(["#123456", "#123456"]);
    applyTheme("system");
    expect(metas.map((meta) => meta.content)).toEqual(["#fafafa", "#171717"]);
  });
});
