// t() of the app (UI-15): placeholders as the server fills them, numbers and dates through Intl, plural forms; the
// same text in pieces, with its numbers apart for RollingText.vue.
import * as fc from "fast-check";
import { describe, expect, it } from "vitest";
import { formatted, segments, type Texts, translate } from "../src/texts";

const english: Texts = {
  language: "en",
  texts: {
    "a.count": "{level}: {count}",
    "a.files": "{count, plural, one {# file} other {# files}}",
    "a.things": "{n, plural, =0 {nothing} one {# thing} other {# things}}",
    "a.watch":
      "{queue, plural, one {# change waits} other {# changes wait}}, {freezes, plural, one {# freeze} other {# freezes}} in {name}",
    "a.left": "{shown} of {total}",
  },
};
const german: Texts = {
  language: "de",
  texts: { "a.files": "{count, plural, one {# Datei} other {# Dateien}}" },
};

describe("translate", () => {
  it("fills in the placeholders and leaves unknown ones", () => {
    expect(translate(english, "a.count", { level: "error", count: 2 })).toBe("error: 2");
    expect(translate(english, "a.left", { shown: 1 })).toBe("1 of {total}");
  });

  it("shows a missing key itself", () => {
    expect(translate(english, "no.such.key")).toBe("no.such.key");
  });

  it("writes numbers as the language does", () => {
    expect(translate(english, "a.count", { level: "x", count: 1234.5 })).toBe("x: 1,234.5");
    expect(formatted("de", 1234.5)).toBe("1.234,5");
  });

  it("gives a counted word the form of its number, in the language's plural rules", () => {
    expect(translate(english, "a.files", { count: 1 })).toBe("1 file");
    expect(translate(english, "a.files", { count: 3 })).toBe("3 files");
    expect(translate(english, "a.files", { count: 1200 })).toBe("1,200 files");
    expect(translate(german, "a.files", { count: 1 })).toBe("1 Datei");
    expect(translate(german, "a.files", { count: 0 })).toBe("0 Dateien");
  });

  it("takes an exact number before the category, and other without a number", () => {
    expect([0, 1, 2].map((n) => translate(english, "a.things", { n }))).toEqual([
      "nothing",
      "1 thing",
      "2 things",
    ]);
    expect(translate(english, "a.things", { n: "?" })).toBe("? things");
  });

  it("chooses each counted number of a text on its own", () => {
    expect(translate(english, "a.watch", { queue: 1, freezes: 3, name: "x" })).toBe(
      "1 change waits, 3 freezes in x",
    );
    expect(translate(english, "a.watch", { queue: 2, freezes: 1, name: "x" })).toBe(
      "2 changes wait, 1 freeze in x",
    );
  });

  it("writes a date in local time with the language's order", () => {
    const at = new Date(2026, 9, 29, 7, 5);
    expect(formatted("en", at)).toBe(
      new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" }).format(at),
    );
    expect(formatted("de", at)).toContain("29.10.2026");
  });
});

describe("segments", () => {
  it("are the filled-in text, with each number apart and the words around it joined", () => {
    expect(segments(english, "a.count", { level: "error", count: 1200 })).toEqual([
      { text: "error: " },
      { number: 1200 },
    ]);
    expect(segments(english, "a.left", { shown: 1 })).toEqual([
      { number: 1 },
      { text: " of {total}" },
    ]);
    expect(segments(german, "a.files", { count: 1 })).toEqual([{ number: 1 }, { text: " Datei" }]);
    expect(segments(german, "a.files", { count: 2 })).toEqual([
      { number: 2 },
      { text: " Dateien" },
    ]);
    expect(segments(english, "a.missing")).toEqual([{ text: "a.missing" }]);
  });
});

describe("any text", () => {
  const name = fc.stringMatching(/^[a-z]{1,8}$/);
  const params = fc.dictionary(name, fc.oneof(fc.string(), fc.integer()));

  it("without a placeholder stays as it is", async () => {
    await fc.assert(
      fc.property(
        fc.string().filter((text) => !text.includes("{")),
        params,
        (text, values) => {
          expect(translate({ language: "en", texts: { key: text } }, "key", values)).toBe(text);
        },
      ),
    );
  });

  it("in pieces reads as the filled-in text", async () => {
    const placeholder = name.map((word) => `{${word}}`);
    const text = fc.array(fc.oneof(fc.string(), placeholder)).map((parts) => parts.join(""));
    await fc.assert(
      fc.property(text, params, fc.constantFrom("en", "de"), (template, values, language) => {
        const texts: Texts = { language, texts: { key: template } };
        const whole = segments(texts, "key", values)
          .map((piece) => ("text" in piece ? piece.text : formatted(language, piece.number)))
          .join("");
        expect(whole).toBe(translate(texts, "key", values));
      }),
    );
  });
});
