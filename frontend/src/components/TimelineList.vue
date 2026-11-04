<script setup lang="ts">
// Things that happened, newest first (STK-02): Tabler's timeline, for the audit, the events and the course of a job.
// Each entry is a card with its time, a title and an optional detail; an icon on a light shade of the entry's colour
// stands beside it, or, simple, no icon at all. The time is the language's (UI-15) and a <time> for machines.
import type { Component } from "vue";
import { useTexts } from "../texts";
import type { Tone } from "./tone";

export interface TimelineEntry {
  key: string | number;
  title: string;
  /** When it happened, as an ISO 8601 time. */
  time: string;
  detail?: string;
  icon?: Component;
  tone?: Tone;
}

defineProps<{ entries: readonly TimelineEntry[]; simple?: boolean }>();

const { format } = useTexts();
</script>

<template>
  <ul class="timeline" :class="{ 'timeline-simple': simple }">
    <li v-for="entry in entries" :key="entry.key" class="timeline-event">
      <div v-if="!simple" class="timeline-event-icon" :class="entry.tone ? `bg-${entry.tone}-lt` : undefined">
        <component
          :is="entry.icon"
          v-if="entry.icon"
          class="icon"
          aria-hidden="true"
        />
      </div>
      <div class="card timeline-event-card">
        <div class="card-body">
          <div class="d-flex flex-wrap gap-2">
            <p class="h4 mb-0">
              {{ entry.title }}
            </p>
            <time class="text-secondary ms-auto" :datetime="entry.time">{{ format(new Date(entry.time)) }}</time>
          </div>
          <p v-if="entry.detail" class="text-secondary mt-1 mb-0">
            {{ entry.detail }}
          </p>
          <slot name="entry" :entry="entry" />
        </div>
      </div>
    </li>
  </ul>
</template>
