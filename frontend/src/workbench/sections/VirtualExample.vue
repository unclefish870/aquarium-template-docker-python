<script setup lang="ts">
// A long list with TanStack Virtual (STK-02): from about 200 rows only the rows in view are drawn, here 2000.
import { useVirtualizer } from "@tanstack/vue-virtual";
import { computed, ref } from "vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";

const ROW = 32;
const { t, language } = useTexts();
const names = computed(() => {
  const faker = demo(language.value, 61);
  return Array.from({ length: 2000 }, (_, index) => `${index + 1}. ${faker.person.fullName()}`);
});
const scroller = ref<HTMLElement | null>(null);
const virtualizer = useVirtualizer(
  computed(() => ({
    count: names.value.length,
    getScrollElement: () => scroller.value,
    estimateSize: () => ROW,
    overscan: 10,
  })),
);
</script>

<template>
  <div
    ref="scroller"
    class="workbench-virtual"
    tabindex="0"
    role="list"
    :aria-label="t('vue.workbench.sample.names')"
  >
    <div class="workbench-virtual-body" :style="{ height: `${virtualizer.getTotalSize()}px` }">
      <div
        v-for="item in virtualizer.getVirtualItems()"
        :key="item.key as number"
        class="workbench-virtual-row"
        role="listitem"
        :style="{ transform: `translateY(${item.start}px)` }"
      >
        {{ names[item.index] }}
      </div>
    </div>
  </div>
</template>
