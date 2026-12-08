<script setup lang="ts">
// One figure of the status, as a card (STK-02): Tabler's subheader for what it counts, the figure large below it,
// rolling to a new value with Number-Flow (still when the device asks for less motion), and a line on what the
// figure means, or several, each on a line of its own. A chart such as a sparkline goes into the slot `chart`; actions into `actions`.
// Screen readers read the figure as the language writes it.
import NumberFlow, { type Format } from "@number-flow/vue";
import type { RouteLocationRaw } from "vue-router";
import { useTexts } from "../texts";
import TileCard from "./TileCard.vue";
import type { Tone } from "./tone";

defineProps<{
  label: string;
  value: number;
  /** How the figure is written, as Intl.NumberFormat takes it: a unit, a percentage, decimal places. */
  format?: Format;
  /** What the figure means; several parts each on a line of its own. */
  hint?: string | readonly string[];
  /** The color of the edge, for a figure that needs attention. */
  status?: Tone;
  to?: RouteLocationRaw;
}>();

const { language } = useTexts();
</script>

<template>
  <TileCard :status="status" :to="to">
    <div class="d-flex align-items-center">
      <div class="subheader">
        {{ label }}
      </div>
      <div v-if="$slots.actions" class="ms-auto">
        <slot name="actions" />
      </div>
    </div>
    <div class="h1 mb-0 mt-2">
      <NumberFlow :value="value" :format="format" :locales="language" />
    </div>
    <div v-if="typeof hint === 'string'" class="text-secondary mt-1">
      {{ hint }}
    </div>
    <div v-else-if="hint" class="text-secondary mt-1">
      <div v-for="line in hint" :key="line">
        {{ line }}
      </div>
    </div>
    <slot name="chart" />
  </TileCard>
</template>
