// The settings users change (FMT-10, UI-08): the definition the server makes from config/settings/settings.xml, read
// once per session, and the values of one scope as `set` shows them. The browser checks a value as the definition
// says before it sends it; the server checks it again and stays authoritative. A list is its entries separated by
// commas, as `set` takes it. A pattern uses only what Python and JavaScript read the same (the definition's load
// checks it); should the browser still fail to read one, it leaves the check to the server.
import { defineQueryOptions } from "@pinia/colada";
import {
  keys,
  type SettingsDefinition,
  type SettingsImport,
  type SettingsView,
  settingsDefinition,
} from "../api/generated";
import type { PreviewLine } from "./feedback";

export type Setting = SettingsDefinition["groups"][number]["settings"][number];
export type Scope = Setting["scopes"][number];
export type Entry = SettingsView["entries"][number];

/** Whose values the page shows: the program's, a role's or an account's. */
export interface Subject {
  scope: Scope;
  /** The role or the account; empty for the program. */
  name: string;
}

/** The definition changes only with a new version of the program; the page reads it once. */
export const definitionQuery = defineQueryOptions({
  key: keys.settingsDefinition(),
  query: ({ signal }) => settingsDefinition({ signal }),
  staleTime: Number.POSITIVE_INFINITY,
});

/** The arguments of `set` that name the subject. */
export function subjectArguments(subject: Subject): { role?: string; user?: string } {
  if (subject.scope === "role") {
    return { role: subject.name };
  }
  return subject.scope === "user" ? { user: subject.name } : {};
}

/** The groups with the settings a scope may store, without empty groups. */
export function groupsFor(
  definition: SettingsDefinition,
  scope: Scope,
): SettingsDefinition["groups"] {
  return definition.groups
    .map((group) => ({
      ...group,
      settings: group.settings.filter((s) => s.scopes.includes(scope)),
    }))
    .filter((group) => group.settings.length > 0);
}

/** Whether the value in effect is stored in this scope, so that it can go back to the inherited one. */
export function storedHere(entry: Entry, scope: Scope): boolean {
  return entry.source === scope;
}

/** An environment variable fixes the value; a stored one has no effect (FMT-11). */
export function fixed(entry: Entry): boolean {
  return entry.source === "environment" || entry.source === "argument";
}

type Translate = (key: string, params?: Record<string, string | number>) => string;

/** The entries of a list in text form, without the spaces around them; an empty text is the empty list. */
export function entriesOf(text: string): string[] {
  return text.trim() === "" ? [] : text.split(",").map((entry) => entry.trim());
}

/** Whether a setting applies: always, or when the setting it names has that value (`enabled-when`). */
export function applies(setting: Setting, values: ReadonlyMap<string, string>): boolean {
  const condition = setting.enabled_when;
  return condition === null || values.get(condition.key) === condition.value;
}

/** Whether a text matches the setting's pattern as a whole; `null` when the browser cannot read the pattern. */
function matches(pattern: string, text: string): boolean | null {
  try {
    return new RegExp(`^(?:${pattern})$`, "u").test(text);
  } catch {
    return null; // the server checks it
  }
}

/** Whether a decimal number lies on a step from the minimum (or 0); counted in whole steps, as the server does. */
function onStep(setting: Setting, text: string): boolean {
  if (setting.step === null) {
    return true;
  }
  const steps = (Number(text) - (setting.minimum ?? 0)) / setting.step;
  return Math.abs(steps - Math.round(steps)) < 1e-9;
}

function number(setting: Setting, text: string, t: Translate): string | null {
  const form = setting.type === "int" ? /^-?\d+$/ : /^-?\d+(\.\d+)?$/;
  if (!form.test(text)) {
    return t("vue.form.invalid");
  }
  const value = Number(text);
  if (setting.minimum !== null && value < setting.minimum) {
    return t("vue.form.too_small", { minimum: setting.minimum });
  }
  if (setting.maximum !== null && value > setting.maximum) {
    return t("vue.form.too_big", { maximum: setting.maximum });
  }
  return onStep(setting, text) ? null : t("vue.settings.step", { step: setting.step ?? 1 });
}

function list(setting: Setting, text: string, t: Translate): string | null {
  const entries = entriesOf(text);
  if (entries.includes("") || new Set(entries).size !== entries.length) {
    return t("vue.settings.list_invalid");
  }
  const wrong = entries.find((entry) =>
    setting.type === "enum"
      ? !setting.choices.includes(entry)
      : setting.pattern !== null && matches(setting.pattern, entry) === false,
  );
  return wrong === undefined ? null : t("vue.settings.entry_invalid", { entry: wrong });
}

/** What is wrong with a value, in the interface's language, or `null`; as `SettingDefinition.parse` checks it. */
export function invalid(setting: Setting, text: string, t: Translate): string | null {
  if (setting.multiple) {
    return list(setting, text, t);
  }
  switch (setting.type) {
    case "bool":
      return text === "true" || text === "false" ? null : t("vue.form.invalid");
    case "enum":
      return setting.choices.includes(text) ? null : t("vue.form.invalid");
    case "int":
    case "float":
      return number(setting, text, t);
    case "string":
      return setting.pattern === null || matches(setting.pattern, text) !== false
        ? null
        : t("vue.form.invalid");
  }
}

/**
 * What an import of a settings document would do (`import setting`, `import preference`), for the dialog that asks:
 * every value that changes, before and after, then every value left out and why, then what the account keeps beside
 * its settings that the document replaces.
 */
export function importLines(report: SettingsImport, t: Translate): PreviewLine[] {
  const whom = (value: { scope: string; subject: string }) =>
    [value.scope, value.subject].filter(Boolean).join(" ");
  return [
    ...report.changes.map((change) => ({
      label: `${whom(change.value)} ${change.value.key}`,
      before: change.before,
      after: change.value.value,
    })),
    ...report.skipped.map((skipped) =>
      t("settings.skipped", {
        whom: whom(skipped.value),
        key: skipped.value.key,
        reason: skipped.reason,
      }),
    ),
    // What the account keeps beside its settings, such as its dashboards' layouts, replaced as a whole.
    ...report.documents.map((kind) => t("settings.document", { kind })),
  ];
}
