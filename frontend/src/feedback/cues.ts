// Cues for the end of a job (block feedback): a tone, a spoken sentence and a notification of the system when one of
// the account's jobs finished or failed, each only when the account chose it (`ui.sounds`, `ui.speech`,
// `ui.notifications`, its own settings, off by default); the notification only while the tab is hidden. They follow
// the signals of the frame (`app/signals.ts`), which hand over each ended job in one tab alone, so that several tabs
// never sound together. The frame runs `useCues()` once.
import { useQuery } from "@pinia/colada";
import { useDocumentVisibility } from "@vueuse/core";
import { computed, type MaybeRefOrGetter, toValue } from "vue";
import { useRouter } from "vue-router";
import { keys, setRead } from "../api/generated";
import { type Job, what } from "../app/jobs";
import { sessionQuery } from "../app/session";
import { onJobEnded } from "../app/signals";
import type { Params } from "../texts";
import { chime, notifySystem, speak } from "./outputs";

/** The settings the account chooses its cues with. */
export type Preference = "ui.sounds" | "ui.speech" | "ui.notifications";

/** The account's choice of cues, as its own settings say (`set --user <itself>`). */
export function useCuePreferences() {
  const session = useQuery(sessionQuery);
  const own = computed(() => ({ user: session.data.value?.account.name ?? "" }));
  const chosen = useQuery({
    key: () => keys.setRead(own.value),
    query: ({ signal }) => setRead(own.value, { signal }),
    enabled: () => session.data.value !== undefined,
  });
  const on = (key: Preference) =>
    computed(() => chosen.data.value?.entries.find((entry) => entry.key === key)?.value === "true");
  return {
    own,
    chosen,
    sounds: on("ui.sounds"),
    speech: on("ui.speech"),
    notifications: on("ui.notifications"),
  };
}

/**
 * Gives the chosen cues for each job the signals hand over, while the scope lives. The frame provides the texts itself
 * and cannot take them from above, so it hands over its `t()` and the language.
 */
export function useCues(
  t: (key: string, params?: Params) => string,
  language: MaybeRefOrGetter<string>,
): void {
  const router = useRouter();
  const session = useQuery(sessionQuery);
  const visibility = useDocumentVisibility();
  const preferences = useCuePreferences();

  onJobEnded((job: Job) => {
    const ok = job.state === "finished";
    const text = t(ok ? "vue.cues.finished" : "vue.cues.failed", { job: what(job) });
    if (preferences.sounds.value) {
      chime(ok);
    }
    if (preferences.speech.value) {
      speak(text, toValue(language));
    }
    if (preferences.notifications.value && visibility.value === "hidden") {
      const program = session.data.value?.program.name ?? "";
      const view = { name: "job", params: { job: job.id } } as const;
      const url = new URL(router.resolve(view).href, window.location.href).href;
      notifySystem(program, text, `job-${job.id}`, url, () => {
        void router.push(view);
      });
    }
  });
}
