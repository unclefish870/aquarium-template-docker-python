// t() of the app (UI-15): placeholders as the server fills them, numbers and dates through Intl, plural forms.
import { describe, expect, it } from "vitest";
import { formatted, type Texts, translate } from "../src/texts";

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
