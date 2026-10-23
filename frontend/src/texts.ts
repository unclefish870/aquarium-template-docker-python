// Texts from the server's i18n files (UI-15): the page hands them over with their placeholders.

/** Texts by dotted key, in the page's language. */
export type Texts = Readonly<Record<string, string>>;

/** Returns a key's text with placeholders like `{count}` filled in; a missing key shows itself. */
export function text(
  texts: Texts,
  key: string,
  params: Readonly<Record<string, string | number>> = {},
): string {
  const template = texts[key] ?? key;
  return template.replace(/\{(\w+)\}/g, (whole, name: string) =>
    name in params ? String(params[name]) : whole,
  );
}
