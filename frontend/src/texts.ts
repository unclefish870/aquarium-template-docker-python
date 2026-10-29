// Texts from the server's i18n files (UI-15), loaded once through GET /api/v1/texts with their placeholders.
// `t()` fills in `{name}` as the server does; numbers and dates in the language of the texts through the
// browser's Intl. A key with forms per plural category (`key.one`, `key.other`) picks the form of `count`.

/** The texts of one language by dotted key, as GET /api/v1/texts delivers them. */
export interface Texts {
  language: string;
  texts: Readonly<Record<string, string>>;
}

export type Value = string | number | Date;
export type Params = Readonly<Record<string, Value>>;

/** Returns a key's text with its placeholders filled in; a missing key shows itself. */
export function translate(texts: Texts, key: string, params: Params = {}): string {
  const template = texts.texts[key] ?? pluralForm(texts, key, params.count) ?? key;
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    return value === undefined ? whole : formatted(texts.language, value);
  });
}

function pluralForm(texts: Texts, key: string, count: Value | undefined): string | undefined {
  if (typeof count !== "number") {
    return undefined;
  }
  const category = formatters(texts.language).plural.select(count);
  return texts.texts[`${key}.${category}`] ?? texts.texts[`${key}.other`];
}

/** A value as the language writes it: numbers with its separators, dates and times in local time. */
export function formatted(language: string, value: Value): string {
  if (typeof value === "number") {
    return formatters(language).number.format(value);
  }
  if (value instanceof Date) {
    return formatters(language).date.format(value);
  }
  return value;
}

interface Formatters {
  number: Intl.NumberFormat;
  date: Intl.DateTimeFormat;
  plural: Intl.PluralRules;
}

// Building a formatter is slow; each language's once.
const made = new Map<string, Formatters>();

function formatters(language: string): Formatters {
  let found = made.get(language);
  if (found === undefined) {
    found = {
      number: new Intl.NumberFormat(language),
      date: new Intl.DateTimeFormat(language, { dateStyle: "medium", timeStyle: "short" }),
      plural: new Intl.PluralRules(language),
    };
    made.set(language, found);
  }
  return found;
}
