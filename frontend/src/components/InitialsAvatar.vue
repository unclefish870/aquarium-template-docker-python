<script setup lang="ts">
// An account's initials in a circle (STK-02): Tabler's avatar on a colour of the palette of ui.json, the same colour
// for the same name, no pictures. The name always stands beside it or in the list's text, so the circle is
// decoration for screen readers.
import { computed } from "vue";
import { paletteOf } from "./tone";

const props = withDefaults(defineProps<{ name: string; size?: "xs" | "sm" | "md" | "lg" }>(), {
  size: "sm",
});

const initials = computed(() => initialsOf(props.name));
const colour = computed(() => `avatar-palette-${paletteOf(props.name)}`);
</script>

<script lang="ts">
/** Up to two letters: the first of the first two words of the name, words split at spaces, dots, @, - and _. */
export function initialsOf(name: string): string {
  const words = name.split(/[\s.@_-]+/u).filter((word) => word !== "");
  const letters = words.slice(0, 2).map((word) => [...word][0] ?? "");
  return letters.join("").toLocaleUpperCase() || "?";
}
</script>

<template>
  <span class="avatar avatar-rounded" :class="[`avatar-${size}`, colour]" aria-hidden="true">{{ initials }}</span>
</template>
