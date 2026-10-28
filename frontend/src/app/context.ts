// What the server hands to the app, and how its views reach the texts.
import type { InjectionKey } from "vue";
import type { Texts } from "../texts";

/**
 * The props of the app's element: the router's base, the events' address, the texts, whether the account is an
 * administrator, and whether the program runs in development mode (a Git checkout).
 */
export interface AppProps {
  base: string;
  source: string;
  texts: Texts;
  admin: boolean;
  development: boolean;
}

/** The texts, provided by App.vue to every view. */
export const TEXTS: InjectionKey<Texts> = Symbol("texts");

/** Whether the program runs in development mode, provided by App.vue. */
export const DEVELOPMENT: InjectionKey<boolean> = Symbol("development");
