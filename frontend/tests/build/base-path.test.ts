// The build names no path of the host (SEC-07): the app's page names its files and the program's addresses below a
// placeholder, which Django replaces with the request's base path; scripts and stylesheets are relative.
import { describe, expect, it } from "vitest";
import { belowPlaceholder, builtUrls, PLACEHOLDER } from "../../build/base-path.ts";

describe("the built page", () => {
  it("names its files below the placeholder, and the scripts and stylesheets theirs relative to themselves", () => {
    const urls = builtUrls("static/build/vue/");
    const at = (hostType: "html" | "js" | "css") =>
      urls("app-AbCd1234.js", { hostType, type: "asset", hostId: "x", ssr: false });
    expect(PLACEHOLDER).toBe("/__aquarium_base__/");
    expect(at("html")).toBe("/__aquarium_base__/static/build/vue/app-AbCd1234.js");
    expect(at("js")).toEqual({ relative: true });
    expect(at("css")).toEqual({ relative: true });
  });

  it("puts every address at the root of the host below the placeholder, nothing else", () => {
    const page = [
      '<link rel="icon" href="/icon.svg" type="image/svg+xml">',
      '<link rel="manifest" href="/manifest.webmanifest">',
      '<script type="module" src="/__aquarium_base__/static/build/vue/app-AbCd1234.js"></script>',
      '<link rel="preconnect" href="//fonts.example">',
      '<a href="#main">skip</a>',
    ].join("\n");
    expect(belowPlaceholder(page).split("\n")).toEqual([
      '<link rel="icon" href="/__aquarium_base__/icon.svg" type="image/svg+xml">',
      '<link rel="manifest" href="/__aquarium_base__/manifest.webmanifest">',
      '<script type="module" src="/__aquarium_base__/static/build/vue/app-AbCd1234.js"></script>',
      '<link rel="preconnect" href="//fonts.example">',
      '<a href="#main">skip</a>',
    ]);
  });
});
