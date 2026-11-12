// t() of the app (UI-15): placeholders as the server fills them, numbers and dates through Intl, plural forms; the
// same text in pieces, with its numbers apart for RollingText.vue.
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { formatted, segments, type Texts, translate } from "../src/texts";

const english: Texts = {
  language: "en",
  texts: {
    "a.count": "{level}: {count}",
    "a.files.one": "{count} file",
    "a.files.other": "{count} files",
    "a.left": "{shown} of {total}",
  },
};
const german: Texts = {
  language: "de",
  texts: { "a.files.one": "{count} Datei", "a.files.other": "{count} Dateien" },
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

  it("picks the plural form of count", () => {
    expect(translate(english, "a.files", { count: 1 })).toBe("1 file");
    expect(translate(english, "a.files", { count: 3 })).toBe("3 files");
    expect(translate(german, "a.files", { count: 0 })).toBe("0 Dateien");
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
    expect(segments(english, "a.missing")).toEqual([{ text: "a.missing" }]);
  });
});

describe("any text", () => {
  const name = fc.stringMatching(/^[a-z]{1,8}$/);
  const params = fc.dictionary(name, fc.oneof(fc.string(), fc.integer()));

  it("without a placeholder stays as it is", () => {
    fc.assert(
      fc.property(
        fc.string().filter((text) => !text.includes("{")),
        params,
        (text, values) => {
          expect(translate({ language: "en", texts: { key: text } }, "key", values)).toBe(text);
        },
      ),
    );
  });

  it("in pieces reads as the filled-in text", () => {
    const placeholder = name.map((word) => `{${word}}`);
    const text = fc.array(fc.oneof(fc.string(), placeholder)).map((parts) => parts.join(""));
    fc.assert(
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
