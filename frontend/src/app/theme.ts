// The account's theme (UI-11): light, dark, or as the device is set. It is a preference of the account, kept on the
// server through `edit preference` (UI-08), and comes with the session. The app puts it on <html> as `data-bs-theme`,
// which the stylesheet follows (build/styles.ts); without a choice the attribute is absent and the device decides.
import { useMutation, useQueryCache } from "@pinia/colada";
import { useStorage } from "@vueuse/core";
import { editPreference, keys, type Session } from "../api/generated";
import { problem, useFeedback } from "./feedback";
import type { UseTexts } from "./session";

export type Theme = Session["account"]["theme"];

export const THEMES: readonly Theme[] = ["light", "dark", "system"];

/**
 * The theme the browser showed last; device comfort, so that the page starts in it before the session says which one
 * the account chose, instead of flashing the device's.
 */
export function useLastTheme() {
  const stored = useStorage<string>("aquarium.theme", "system");
  return {
    get: (): Theme =>
      (THEMES as readonly string[]).includes(stored.value) ? (stored.value as Theme) : "system",
    set: (theme: Theme) => {
      stored.value = theme;
    },
  };
}

/** Shows the theme on the page. */
export function applyTheme(theme: Theme, root: HTMLElement = document.documentElement): void {
  if (theme === "system") {
    delete root.dataset.bsTheme;
  } else {
    root.dataset.bsTheme = theme;
  }
}

/**
 * Stores the account's choice and says so when that fails; the page follows once the session says so. App.vue holds
 * the one choice, for the theme switch and the command palette alike.
 */
export function useThemeChoice(t: UseTexts["t"]) {
  const cache = useQueryCache();
  const feedback = useFeedback();
  const mutation = useMutation({
    mutation: (theme: Theme) => editPreference({ theme }),
    onSuccess: async (report) => {
      applyTheme(report.theme);
      await cache.invalidateQueries({ key: keys.session() });
    },
  });

  async function choose(theme: Theme): Promise<void> {
    try {
      await mutation.mutateAsync(theme);
    } catch (error) {
      feedback.notify(problem(error, t), "danger");
    }
  }

  return { choose, busy: mutation.isLoading };
}
