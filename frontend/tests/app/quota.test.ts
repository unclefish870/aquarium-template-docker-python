import { describe, expect, it } from "vitest";
import { quotaCores } from "../../src/app/quota";

describe("the CPU quota", () => {
  it("is read in cores", () => {
    expect(quotaCores("400000 100000")).toBe(4);
    expect(quotaCores("150000 100000")).toBe(1.5);
    expect(quotaCores(" 100000 300000 ")).toBe(0.33);
  });

  it("is none without a quota or when it cannot be read", () => {
    for (const quota of [
      null,
      undefined,
      "",
      "none",
      "max 100000",
      "100000",
      "a b",
      "100000 0",
      "1 2 3",
    ]) {
      expect(quotaCores(quota)).toBeNull();
    }
  });
});
