<script setup lang="ts">
// The events island of the status page: loads the events from the server, then filters them in the browser.
import { onMounted, ref } from "vue";
import { type EventEntry, loadEvents } from "../events";
import { type Texts, text } from "../texts";
import EventFilter from "./EventFilter.vue";

const props = defineProps<{ source: string; texts: Texts }>();

const events = ref<EventEntry[]>();
const failed = ref(false);

onMounted(async () => {
  try {
    events.value = await loadEvents(props.source);
  } catch {
    failed.value = true;
  }
});
</script>

<template>
  <p v-if="failed" class="message error" role="alert">
    {{ text(texts, "vue.events.failed") }}
  </p>
  <p v-else-if="events === undefined">
    {{ text(texts, "vue.events.loading") }}
  </p>
  <EventFilter v-else :events="events" :texts="texts" />
</template>
