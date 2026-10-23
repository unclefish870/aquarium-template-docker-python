import { describe, expect, it } from "vitest";
import { text } from "../src/texts";

describe("text", () => {
  it("fills in the placeholders", () => {
    expect(text({ shown: "{shown} of {total}" }, "shown", { shown: 2, total: 3 })).toBe("2 of 3");
  });

  it("keeps a placeholder without a value", () => {
    expect(text({ shown: "{shown} of {total}" }, "shown", { shown: 2 })).toBe("2 of {total}");
  });

  it("shows a missing key as itself", () => {
    expect(text({}, "vue.missing")).toBe("vue.missing");
  });
});
