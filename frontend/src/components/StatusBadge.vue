<script setup lang="ts">
// A state in words on a light shade of its colour (STK-02): Tabler's badge `bg-*-lt`, for job states, roles and
// tags. The text says the state, the colour only repeats it (UI-14); a dot in front, pulsing if asked, marks a state
// that is still going on.
import StatusDot from "./StatusDot.vue";
import type { Tone } from "./tone";

defineProps<{ tone: Tone; label: string; dot?: boolean; pulse?: boolean }>();
</script>

<template>
  <span class="badge" :class="`bg-${tone}-lt`">
    <StatusDot v-if="dot" :tone="tone" :pulse="pulse" />
    {{ label }}
  </span>
</template>
