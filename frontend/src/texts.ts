// Texts from the server's i18n files (UI-15), loaded once through GET /api/v1/texts with their placeholders.
// `t()` fills in `{name}` as the server does; numbers and dates in the language of the texts through the
// browser's Intl. A number that names something counted takes its words in its plural form, as ICU writes it:
// `{files, plural, one {# file} other {# files}}`, `#` for the number, `=0` and the like for an exact number before the
// category, `other` always there; the CLI does the same (platform/i18n.py). The app and the islands provide the texts to
// their components under `TEXTS`; `useTexts()` reads them there.
import { type ComputedRef, computed, type InjectionKey, inject, type Ref } from "vue";

/** The texts of one language by dotted key, as GET /api/v1/texts delivers them. */
export interface Texts {
  language: string;
  texts: Readonly<Record<string, string>>;
}

export type Value = string | number | Date;
export type Params = Readonly<Record<string, Value>>;

/** Returns a key's text with its placeholders filled in; a missing key shows itself. */
export function translate(texts: Texts, key: string, params: Params = {}): string {
  return template(texts, key, params).replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    return value === undefined ? whole : formatted(texts.language, value);
  });
}

/** A piece of a filled-in text: words, or a number that may roll to its next value. */
export type Segment = { text: string } | { number: number };

/** A key's text as `translate()` fills it in, with each number apart from the words around it. */
export function segments(texts: Texts, key: string, params: Params = {}): Segment[] {
  const parts: Segment[] = [];
  for (const piece of template(texts, key, params).split(/(\{\w+\})/)) {
    const value = /^\{\w+\}$/.test(piece) ? params[piece.slice(1, -1)] : undefined;
    if (typeof value === "number") {
      parts.push({ number: value });
      continue;
    }
    const text = value === undefined ? piece : formatted(texts.language, value);
    const last = parts.at(-1);
    if (last !== undefined && "text" in last) {
      last.text += text;
    } else if (text !== "") {
      parts.push({ text });
    }
  }
  return parts;
}

function template(texts: Texts, key: string, params: Params): string {
  const text = texts.texts[key];
  return text === undefined ? key : plurals(texts.language, text, params);
}

const PLURAL = /\{(\w+), plural,/;
const FORM = /\s*(=\d+|zero|one|two|few|many|other)\s*\{/y;

/** Each `{name, plural, …}` replaced by the form of `name`, `#` in it by `{name}`. */
function plurals(language: string, text: string, params: Params): string {
  let done = "";
  let rest = text;
  for (let found = PLURAL.exec(rest); found !== null; found = PLURAL.exec(rest)) {
    const name = found[1] ?? "";
    const [forms, end] = pluralForms(rest, found.index + found[0].length);
    const value = params[name];
    const chosen =
      typeof value === "number"
        ? (forms[`=${value}`] ?? forms[formatters(language).plural.select(value)] ?? forms.other)
        : forms.other;
    done += rest.slice(0, found.index) + (chosen ?? "").replaceAll("#", `{${name}}`);
    rest = rest.slice(end);
  }
  return done + rest;
}

/** The forms of a plural block whose selectors begin at `start`, and the index after the block. */
function pluralForms(text: string, start: number): [Record<string, string>, number] {
  const forms: Record<string, string> = {};
  let position = start;
  for (;;) {
    FORM.lastIndex = position;
    const form = FORM.exec(text);
    if (form === null) {
      break;
    }
    const begin = FORM.lastIndex;
    let depth = 1;
    let index = begin;
    while (depth > 0 && index < text.length) {
      depth += text[index] === "{" ? 1 : text[index] === "}" ? -1 : 0;
      index += 1;
    }
    forms[form[1] ?? "other"] = text.slice(begin, index - 1);
    position = index;
  }
  const closing = text.indexOf("}", position);
  return [forms, closing < 0 ? text.length : closing + 1];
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

/** The texts, provided by App.vue to every view and by an island to its components. */
export const TEXTS: InjectionKey<Readonly<Ref<Texts>>> = Symbol("texts");

export interface UseTexts {
  /** A key's text with its placeholders filled in (UI-15). */
  t: (key: string, params?: Params) => string;
  /** A number or a date as the language writes it. */
  format: (value: Value) => string;
  /** A key's text in pieces, its numbers apart, for figures that roll (RollingText.vue). */
  parts: (key: string, params?: Params) => Segment[];
  language: ComputedRef<string>;
}

export function useTexts(): UseTexts {
  const texts = inject(TEXTS);
  if (texts === undefined) {
    throw new Error("useTexts() needs the texts that App.vue or an island provides");
  }
  return {
    t: (key, params) => translate(texts.value, key, params),
    format: (value) => formatted(texts.value.language, value),
    parts: (key, params) => segments(texts.value, key, params),
    language: computed(() => texts.value.language),
  };
}
