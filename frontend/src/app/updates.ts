// A new version of the program (UI-05): when the session reports another version than the one the page was loaded
// with, the app offers to reload, and never reloads by itself, so that nothing typed is lost. The block
// `installable-app` hands in how to reload: with its service worker, the new one has to take over first.
import { defineStore } from "pinia";
import { ref } from "vue";

export const useUpdates = defineStore("updates", () => {
  const available = ref(false);
  let reloader: () => void | Promise<void> = () => window.location.reload();

  /** Offers the reload. */
  function offer(): void {
    available.value = true;
  }

  /** How the page loads the new version. */
  function reloadWith(how: () => void | Promise<void>): void {
    reloader = how;
  }

  async function reload(): Promise<void> {
    await reloader();
  }

  return { available, offer, reloadWith, reload };
});
