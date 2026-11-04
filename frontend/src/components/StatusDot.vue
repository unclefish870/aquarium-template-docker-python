<script setup lang="ts">
// A coloured dot for a state that changes (STK-02): Tabler's status dot, pulsing while something runs, still when the
// device asks for less motion. With a label the dot is an image that says its state to screen readers and as a
// tooltip; without one it is decoration beside text that says the state (UI-14).
import type { Tone } from "./tone";

defineProps<{ tone: Tone; label?: string; pulse?: boolean }>();
</script>

<template>
  <span
    class="status-dot"
    :class="[`status-${tone}`, { 'status-dot-animated': pulse }]"
    :role="label ? 'img' : undefined"
    :aria-label="label"
    :aria-hidden="label ? undefined : 'true'"
    :title="label"
  />
</template>
