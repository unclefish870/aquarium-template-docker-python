<script setup lang="ts">
// The events with their filter.
import { inject } from "vue";
import EventFilter from "../../components/EventFilter.vue";
import { text } from "../../texts";
import { TEXTS } from "../context";
import { useEventsStore } from "../store";

const texts = inject(TEXTS, {});
const store = useEventsStore();
</script>

<template>
  <h2>{{ text(texts, "vue.app.events") }}</h2>
  <EventFilter :events="store.events" :texts="texts" />
</template>
