<script setup lang="ts">
// Several accounts at a glance (STK-02): Tabler's stacked avatar list, the first few with their initials and one more
// circle with the number of the rest. Screen readers hear the names instead.
import { computed } from "vue";
import InitialsAvatar from "./InitialsAvatar.vue";

const props = withDefaults(defineProps<{ names: readonly string[]; shown?: number }>(), { shown: 4 });

const first = computed(() => props.names.slice(0, props.shown));
const rest = computed(() => props.names.length - first.value.length);
</script>

<template>
  <div class="avatar-list avatar-list-stacked">
    <InitialsAvatar v-for="(name, index) in first" :key="index" :name="name" />
    <span v-if="rest > 0" class="avatar avatar-sm avatar-rounded" aria-hidden="true">+{{ rest }}</span>
    <span class="visually-hidden">{{ names.join(", ") }}</span>
  </div>
</template>
