<script setup lang="ts">
// An account's initials in a circle (STK-02): BootstrapVueNext's avatar in the accent of ui.json, no pictures. The
// name always stands beside it, so the circle is decoration for screen readers.
import { BAvatar } from "bootstrap-vue-next";
import { computed } from "vue";

const props = defineProps<{ name: string }>();

const initials = computed(() => initialsOf(props.name));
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
  <BAvatar
    :text="initials"
    variant="primary"
    size="sm"
    aria-hidden="true"
    class="initials"
  />
</template>
