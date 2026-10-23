// What the server hands to the app, and how its views reach the texts.
import type { InjectionKey } from "vue";
import type { Texts } from "../texts";

/** The props of the app's element: the router's base, the events' address, the texts. */
export interface AppProps {
  base: string;
  source: string;
  texts: Texts;
}

/** The texts, provided by App.vue to every view. */
export const TEXTS: InjectionKey<Texts> = Symbol("texts");
