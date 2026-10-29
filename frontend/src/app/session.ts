// What the app reads before it shows a view (UI-05): the signed-in account and the program, and the texts of
// the interface (UI-15). Both are server state in Pinia Colada (UI-08); the views reach the texts through
// `useTexts()`, which App.vue provides once they are there.
import { defineQueryOptions } from "@pinia/colada";
import { type ComputedRef, computed, type InjectionKey, inject, type Ref } from "vue";
import { keys, session, texts } from "../api/generated";
import { formatted, type Params, type Texts, translate, type Value } from "../texts";

export const sessionQuery = defineQueryOptions({ key: keys.session(), query: () => session() });

export const textsQuery = defineQueryOptions({ key: keys.texts(), query: () => texts() });

/** The texts, provided by App.vue to every view. */
export const TEXTS: InjectionKey<Readonly<Ref<Texts>>> = Symbol("texts");

export interface UseTexts {
  /** A key's text with its placeholders filled in (UI-15). */
  t: (key: string, params?: Params) => string;
  /** A number or a date as the language writes it. */
  format: (value: Value) => string;
  language: ComputedRef<string>;
}

export function useTexts(): UseTexts {
  const texts = inject(TEXTS);
  if (texts === undefined) {
    throw new Error("useTexts() needs the texts that App.vue provides");
  }
  return {
    t: (key, params) => translate(texts.value, key, params),
    format: (value) => formatted(texts.value.language, value),
    language: computed(() => texts.value.language),
  };
}

/** The sign-in page, which sends the browser back to where it was (Django's `next`, UI-03). */
export function signInAddress(at: Pick<Location, "pathname" | "search" | "hash">): string {
  return `/login?next=${encodeURIComponent(`${at.pathname}${at.search}${at.hash}`)}`;
}
