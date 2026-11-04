// The colours of a tool's output become classes, never HTML or inline styles (block logview, SEC-08).
import { describe, expect, it } from "vitest";
import { createReader, nearest } from "../../src/logview/ansi";

const ESC = "\u001b";

describe("the output's colours", () => {
  it("keeps plain text as it is, markup characters too", () => {
    const read = createReader();
    expect(read('a <b> & "c"')).toEqual([{ text: 'a <b> & "c"', classes: [] }]);
    expect(read("")).toEqual([]);
  });

  it("turns the eight colours and their bright forms into classes", () => {
    const read = createReader();
    expect(read(`${ESC}[31merror${ESC}[0m done ${ESC}[92mok${ESC}[0m`)).toEqual([
      { text: "error", classes: ["ansi-red-fg"] },
      { text: " done ", classes: [] },
      { text: "ok", classes: ["ansi-green-fg"] },
    ]);
  });

  it("rounds 256 and true colours to the nearest of the eight, and emphasis to classes", () => {
    const read = createReader();
    const [first, second] = read(
      `${ESC}[1;38;2;250;10;10mbold red${ESC}[0m${ESC}[48;5;21mblue${ESC}[0m`,
    );
    expect(first).toEqual({ text: "bold red", classes: ["ansi-bold", "ansi-red-fg"] });
    expect(second).toEqual({ text: "blue", classes: ["ansi-blue-bg"] });
    expect(nearest([200, 200, 40])).toBe("yellow");
  });

  it("carries a colour on to the next lines until it is reset, as a terminal does", () => {
    const read = createReader();
    read(`${ESC}[33mwarning starts`);
    expect(read("and goes on")).toEqual([{ text: "and goes on", classes: ["ansi-yellow-fg"] }]);
    read(`${ESC}[0m`);
    expect(read("plain again")).toEqual([{ text: "plain again", classes: [] }]);
  });

  it("never lets markup of the output through", () => {
    const read = createReader();
    const pieces = read(`${ESC}[31m<img src=x onerror=alert(1)>${ESC}[0m`);
    expect(pieces).toEqual([{ text: "<img src=x onerror=alert(1)>", classes: ["ansi-red-fg"] }]);
  });
});
