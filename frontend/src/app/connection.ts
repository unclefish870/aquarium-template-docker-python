// The connection to the program (UI-05): when a call cannot reach it, or the browser goes offline, the app says
// "reconnecting" and asks /health, at first every two seconds, then less often; while the program restores a backup,
// or recovers and the steward gave up waiting for it (with the request ID), the app says so and asks again the same way. Once it answers, every query asks again, without reloading the page,
// so that nothing typed is lost. The texts for this come with the build in every language (`offline.*`), because
// without the program the texts of the API cannot load (UI-15). With the service worker the app's page comes from
// the browser, so the app has to say what the maintenance page would.
import { useQueryCache } from "@pinia/colada";
import { useEventListener, useStorage } from "@vueuse/core";
import { defineStore } from "pinia";
import { onScopeDispose, ref, watch } from "vue";
import { healthy, onReached } from "../api/http";
import type { Texts } from "../texts";
import { readAgain } from "./polling";

export const FIRST_TRY = 2_000;
const LAST_TRY = 30_000;

// The `offline` texts of every i18n file, bundled at build: a few lines per language.
const I18N = "../../../config/frontend/i18n/";
// Stryker disable all: Vite reads the pattern and the options when it builds, so they stay literals
const bundled = import.meta.glob<Record<string, string>>("../../../config/frontend/i18n/*.json", {
  import: "offline",
  eager: true,
});
// Stryker restore all

/** The bundled `offline.*` texts of the language; English when the build has none of it. */
export function offlineTexts(language: string): Texts {
  const found = bundled[`${I18N}${language}.json`] ?? bundled[`${I18N}en.json`] ?? {};
  const texts = Object.entries(found).map(([key, text]) => [`offline.${key}`, text] as const);
  return { language, texts: Object.fromEntries(texts) };
}

/** The language of the texts the browser loaded last; device comfort, for the time without a connection. */
export function useLastLanguage() {
  return useStorage("aquarium.language", "en");
}

export const useConnection = defineStore("connection", () => {
  const lost = ref(false);
  const maintenance = ref(false);
  /** The request ID of the last call the steward gave up on while the program recovers; `null` otherwise. */
  const recovering = ref<string | null>(null);
  return { lost, maintenance, recovering };
});

/** Watches the connection while the calling component lives; App.vue calls it once. */
export function useConnectionWatch(): void {
  const connection = useConnection();
  const cache = useQueryCache();
  let wait = FIRST_TRY;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let asking = false;
  let gone = false; // the component ended: a check still under way asks no more

  onReached((how, requestId) => {
    if (how === "unreached") {
      connection.lost = true;
    } else {
      connection.maintenance = how === "maintenance";
      connection.recovering = how === "recovering" ? (requestId ?? "") : null;
    }
  });
  useEventListener(window, "offline", () => {
    connection.lost = true;
  });
  useEventListener(window, "online", () => {
    if (connection.lost) {
      clearTimeout(timer);
      void ask();
    }
  });

  /** One check at a time: /health while the program cannot be reached, the queries during a restore. */
  async function ask(): Promise<void> {
    if (asking) {
      return;
    }
    asking = true;
    try {
      if (connection.lost) {
        connection.lost = !(await healthy());
      } else if (connection.maintenance || connection.recovering !== null) {
        await readAgain(cache);
      }
    } finally {
      asking = false;
    }
    clearTimeout(timer);
    if (!gone && trouble()) {
      wait = Math.min(wait * 2, LAST_TRY);
      timer = setTimeout(() => void ask(), wait);
    }
  }

  function trouble(): boolean {
    return connection.lost || connection.maintenance || connection.recovering !== null;
  }

  watch(trouble, (trouble) => {
    clearTimeout(timer);
    if (trouble) {
      wait = FIRST_TRY;
      timer = setTimeout(() => void ask(), wait);
    } else {
      void readAgain(cache);
    }
  });
  onScopeDispose(() => {
    gone = true;
    clearTimeout(timer);
    onReached(() => undefined);
  });
}
