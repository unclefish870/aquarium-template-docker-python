<script setup lang="ts">
// The command palette (STK-02), opened with Ctrl+K or ⌘K: one field that searches the entries of palette.ts with
// Fuse.js as the user types. Arrow keys move through the hits, Enter runs the chosen one; the field is a combobox
// with its list (WAI-ARIA), so that screen readers follow the choice.
import { BModal } from "bootstrap-vue-next";
import { computed, ref, useId, watch } from "vue";
import { type PaletteEntry, search } from "./palette";
import { useTexts } from "./session";

const props = defineProps<{ entries: readonly PaletteEntry[] }>();
const open = defineModel<boolean>({ required: true });

const { t } = useTexts();
const id = useId();
const query = ref("");
const chosen = ref(0);
const field = ref<HTMLInputElement | null>(null);

const hits = computed(() => search(props.entries, query.value));
const active = computed(() => hits.value[chosen.value]);

watch(query, () => {
  chosen.value = 0;
});
watch(open, (now) => {
  if (now) {
    query.value = "";
    chosen.value = 0;
  }
});

function move(step: number): void {
  const count = hits.value.length;
  if (count > 0) {
    chosen.value = (chosen.value + step + count) % count;
  }
}

function run(entry: PaletteEntry | undefined): void {
  if (entry !== undefined) {
    open.value = false;
    entry.run();
  }
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('vue.palette.title')"
    :header-close-label="t('vue.feedback.close')"
    no-footer
    scrollable
    @shown="field?.focus()"
  >
    <input
      :id="`${id}-query`"
      ref="field"
      v-model="query"
      class="form-control mb-3"
      type="search"
      role="combobox"
      autocomplete="off"
      :aria-label="t('vue.palette.search')"
      :aria-expanded="hits.length > 0"
      :aria-controls="`${id}-hits`"
      :aria-activedescendant="active ? `${id}-${active.id}` : undefined"
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      @keydown.enter.prevent="run(active)"
    >
    <ul
      v-if="hits.length > 0"
      :id="`${id}-hits`"
      role="listbox"
      class="list-group"
      :aria-label="t('vue.palette.hits')"
    >
      <!-- eslint-disable-next-line vuejs-accessibility/click-events-have-key-events, vuejs-accessibility/interactive-supports-focus -- the field keeps the focus and names the chosen option (aria-activedescendant) -->
      <li
        v-for="(entry, index) in hits"
        :id="`${id}-${entry.id}`"
        :key="entry.id"
        role="option"
        :aria-selected="index === chosen"
        class="list-group-item list-group-item-action palette-entry"
        :class="{ active: index === chosen }"
        @click="run(entry)"
        @mousemove="chosen = index"
      >
        <span class="d-block">{{ entry.label }}</span>
        <small class="palette-detail">{{ entry.detail }}</small>
      </li>
    </ul>
    <p v-else role="status" class="mb-0">
      {{ t("vue.palette.none") }}
    </p>
  </BModal>
</template>
