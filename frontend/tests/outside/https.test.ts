// The warning for access from outside without HTTPS (SEC-07, UI-18): only off the machine and without HTTPS.
import { describe, expect, it } from "vitest";
import { withoutHttps } from "../../src/outside/https";

describe("the warning without HTTPS", () => {
  it("warns for plain HTTP from another machine only", () => {
    expect(withoutHttps({ protocol: "http:", hostname: "nas.home" })).toBe(true);
    expect(withoutHttps({ protocol: "http:", hostname: "192.168.1.20" })).toBe(true);
    expect(withoutHttps({ protocol: "https:", hostname: "nas.home" })).toBe(false);
    for (const hostname of ["localhost", "127.0.0.1", "127.1.2.3", "[::1]"]) {
      expect(withoutHttps({ protocol: "http:", hostname })).toBe(false);
    }
    expect(withoutHttps({ protocol: "http:", hostname: "127.0.0.1.example" })).toBe(true);
  });
});
