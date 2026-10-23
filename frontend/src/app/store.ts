// Pinia only for state that several views share (UI-09): both views show the same events.
import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { countLevels, type EventEntry, loadEvents } from "../events";

export const useEventsStore = defineStore("events", () => {
  const source = ref("");
  const events = ref<EventEntry[]>([]);
  const state = ref<"loading" | "ready" | "failed">("loading");
  // Once the events were there, the views stay while they load again (and keep the focus).
  const loaded = ref(false);
  const counts = computed(() => [...countLevels(events.value)]);

  /** Loads the events from the address, or again from the last one. */
  async function load(from: string = source.value): Promise<void> {
    source.value = from;
    state.value = "loading";
    try {
      events.value = await loadEvents(from);
      state.value = "ready";
      loaded.value = true;
    } catch {
      state.value = "failed";
    }
  }

  return { source, events, state, loaded, counts, load };
});
