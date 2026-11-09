// The account's theme (UI-11): light, dark, or as the device is set. It is a preference of the account, kept on the
// server as its setting `ui.theme` (`set ui.theme <theme> --user <itself>`, UI-08), and comes with the session. The app puts it on <html> as `data-bs-theme`,
// which the stylesheet follows (build/styles.ts); without a choice the attribute is absent and the device decides.
import { useMutation, useQuery, useQueryCache } from "@pinia/colada";
import { useStorage } from "@vueuse/core";
import { keys, type Session, set, setRead } from "../api/generated";
import { LAST_THEME } from "../last-theme";
import { problem, useFeedback } from "./feedback";
import { readAgain } from "./polling";
import { sessionQuery, type UseTexts } from "./session";
import { tellTabs } from "./tabs";

export type Theme = Session["account"]["theme"];

export const THEMES: readonly Theme[] = ["light", "dark", "system"];

/**
 * The theme the browser showed last; device comfort, so that the page starts in it before the session says which one
 * the account chose, instead of flashing the device's.
 */
export function useLastTheme() {
  const stored = useStorage<string>(LAST_THEME, "system");
  return {
    get: (): Theme =>
      (THEMES as readonly string[]).includes(stored.value) ? (stored.value as Theme) : "system",
    set: (theme: Theme) => {
      stored.value = theme;
    },
  };
}

/**
 * Shows the theme on the page, and in the colour of the browser's frame (`theme-color`, block installable-app): the
 * page's head names one per device setting; with the account's choice both take the background of the chosen one.
 */
export function applyTheme(theme: Theme, root: HTMLElement = document.documentElement): void {
  if (theme === "system") {
    delete root.dataset.bsTheme;
  } else {
    root.dataset.bsTheme = theme;
  }
  const background = getComputedStyle(root).getPropertyValue("--color-background").trim();
  for (const meta of root.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
    meta.dataset.device ??= meta.content;
    meta.content = theme === "system" || background === "" ? meta.dataset.device : background;
  }
}

/**
 * Stores the account's choice and says so when that fails; the page follows once the session says so. App.vue holds
 * the one choice, for the theme switch and the command palette alike. A change names the version of the settings
 * (`If-Match`), read right before, since the switch shows no form that read it.
 */
export function useThemeChoice(t: UseTexts["t"]) {
  const cache = useQueryCache();
  const feedback = useFeedback();
  const session = useQuery(sessionQuery);
  const mutation = useMutation({
    mutation: async (theme: Theme) => {
      const own = { key: "ui.theme", user: session.data.value?.account.name };
      const { version } = await setRead(own);
      return set({ ...own, value: theme }, { ifMatch: version });
    },
    onSuccess: async (_, theme) => {
      applyTheme(theme);
      await readAgain(cache, keys.session(), ["api", "set_read"]);
      tellTabs({ kind: "preferences" });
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
