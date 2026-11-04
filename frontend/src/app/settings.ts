// The settings users change (FMT-10, UI-08): the definition the server makes from config/settings/settings.xml, read
// once per session, and the values of one scope as `set` shows them. The browser checks a value as the definition
// says before it sends it; the server checks it again and stays authoritative.
import { defineQueryOptions } from "@pinia/colada";
import {
  keys,
  type SettingsDefinition,
  type SettingsView,
  settingsDefinition,
} from "../api/generated";

export type Setting = SettingsDefinition["groups"][number]["settings"][number];
export type Scope = Setting["scopes"][number];
export type Entry = SettingsView["entries"][number];
export type Source = Entry["source"];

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

/** What is wrong with a value, in the interface's language, or `null`; as `SettingDefinition.parse` checks it. */
export function invalid(setting: Setting, text: string, t: Translate): string | null {
  switch (setting.type) {
    case "bool":
      return text === "true" || text === "false" ? null : t("vue.form.invalid");
    case "enum":
      return setting.choices.includes(text) ? null : t("vue.form.invalid");
    case "int": {
      if (!/^-?[0-9]+$/.test(text)) {
        return t("vue.form.invalid");
      }
      const number = Number(text);
      if (setting.minimum !== null && number < setting.minimum) {
        return t("vue.form.too_small", { minimum: setting.minimum });
      }
      if (setting.maximum !== null && number > setting.maximum) {
        return t("vue.form.too_big", { maximum: setting.maximum });
      }
      return null;
    }
    case "string":
      return setting.pattern === null || new RegExp(`^(?:${setting.pattern})$`, "u").test(text)
        ? null
        : t("vue.form.invalid");
  }
}
