<script setup lang="ts">
// A card in one of Tabler's variants (STK-02): a coloured edge at the top or the start for a state that needs
// attention, a ribbon for something new, or the whole card as a link to a view, a tile that lifts on hover. The edge
// only repeats in colour what the card says in words (UI-14).
import { type RouteLocationRaw, RouterLink } from "vue-router";
import type { Tone } from "./tone";

defineProps<{
  title?: string;
  /** The colour of the edge. */
  status?: Tone;
  /** Where the edge runs: along the top (the default) or down the start. */
  statusSide?: "top" | "start";
  /** A short word on the ribbon in the corner, such as "new". */
  ribbon?: string;
  /** The view the card leads to. */
  to?: RouteLocationRaw;
}>();
</script>

<template>
  <component
    :is="to ? RouterLink : 'div'"
    :to="to"
    class="card"
    :class="{ 'card-link card-link-pop': to }"
  >
    <div v-if="status" :class="[`card-status-${statusSide ?? 'top'}`, `bg-${status}`]" />
    <div v-if="ribbon" class="ribbon">
      {{ ribbon }}
    </div>
    <div class="card-body">
      <p v-if="title" class="card-title">
        {{ title }}
      </p>
      <slot />
    </div>
    <div v-if="$slots.footer" class="card-footer">
      <slot name="footer" />
    </div>
  </component>
</template>
