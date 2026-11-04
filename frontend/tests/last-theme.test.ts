// The pages outside the app start in the theme the app showed last in this browser (last-theme.ts).
import { afterEach, describe, expect, it, vi } from "vitest";
import { LAST_THEME, showLastTheme } from "../src/last-theme";

describe("the last theme of the app", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("is shown on a page that names none", () => {
    localStorage.setItem(LAST_THEME, "dark");
    const root = document.createElement("html");
    showLastTheme(root);
    expect(root.dataset.bsTheme).toBe("dark");
  });

  it("leaves the device's, a theme Django named, and anything else alone", () => {
    const root = document.createElement("html");
    localStorage.setItem(LAST_THEME, "system");
    showLastTheme(root);
    expect(root.dataset.bsTheme).toBeUndefined();
    localStorage.setItem(LAST_THEME, "dark");
    root.dataset.bsTheme = "light";
    showLastTheme(root);
    expect(root.dataset.bsTheme).toBe("light");
  });

  it("does without storage", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const root = document.createElement("html");
    showLastTheme(root);
    expect(root.dataset.bsTheme).toBeUndefined();
  });
});
