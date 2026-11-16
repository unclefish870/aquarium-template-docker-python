import { describe, expect, it } from "vitest";
import { proxyNotTrusted } from "../../src/app/proxy";

describe("proxyNotTrusted", () => {
  it("is true only when the browser came over HTTPS and the program saw HTTP", () => {
    expect(proxyNotTrusted({ protocol: "https:" }, false)).toBe(true);
    expect(proxyNotTrusted({ protocol: "https:" }, true)).toBe(false);
    expect(proxyNotTrusted({ protocol: "http:" }, false)).toBe(false);
    expect(proxyNotTrusted({ protocol: "https:" }, undefined)).toBe(false); // the session still loads
  });
});
