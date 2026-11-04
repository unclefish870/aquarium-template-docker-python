<script setup lang="ts">
// The log and output view (block logview, STK-02): the lines of a job's process in a virtual list, so that ten
// thousand lines scroll as smoothly as ten, with the colours of its tools. Display only, never a shell. It follows
// the end while the user is there; scrolled up, it stays and offers to go back to the end.
import { useVirtualizer } from "@tanstack/vue-virtual";
import { BButton } from "bootstrap-vue-next";
import { computed, nextTick, ref, shallowRef, useId, watch } from "vue";
import type { JobOutput } from "../api/generated";
import { useTexts } from "../app/session";
import { createReader, type Segment } from "./ansi";
import "./logview.scss";

const props = defineProps<{ lines: readonly JobOutput["lines"][number][]; label: string }>();

/** The height of one line in pixels; logview.scss gives every line this height. */
const ROW = 24;

const { t } = useTexts();
const id = useId();
const scroller = ref<HTMLElement | null>(null);
const following = ref(true);

// The pieces of each line by its number; a colour carries over from line to line, so they are read in order once.
const pieces = shallowRef(new Map<number, readonly Segment[]>());
let read = createReader();
watch(
  () => props.lines,
  (lines, before) => {
    const known = pieces.value;
    const continues = before !== undefined && lines[0]?.id === before[0]?.id;
    const next = continues ? new Map(known) : new Map<number, readonly Segment[]>();
    if (!continues) {
      read = createReader();
    }
    for (const line of lines) {
      if (!next.has(line.id)) {
        next.set(line.id, read(line.text));
      }
    }
    pieces.value = next;
  },
  { immediate: true },
);

const virtualizer = useVirtualizer(
  computed(() => ({
    count: props.lines.length,
    getScrollElement: () => scroller.value,
    estimateSize: () => ROW,
    overscan: 20,
  })),
);
const rows = computed(() => virtualizer.value.getVirtualItems());
const height = computed(() => `${virtualizer.value.getTotalSize()}px`);

function toEnd(): void {
  following.value = true;
  if (props.lines.length > 0) {
    virtualizer.value.scrollToIndex(props.lines.length - 1, { align: "end" });
  }
}

function scrolled(): void {
  const element = scroller.value;
  if (element !== null) {
    following.value = element.scrollHeight - element.scrollTop - element.clientHeight < ROW;
  }
}

watch(
  () => props.lines.length,
  async () => {
    if (following.value) {
      await nextTick();
      toEnd();
    }
  },
  { immediate: true },
);
</script>

<template>
  <div class="log-frame">
    <div
      :id="id"
      ref="scroller"
      class="log-view"
      role="log"
      aria-live="off"
      :aria-label="label"
      tabindex="0"
      @scroll.passive="scrolled"
    >
      <div class="log-space" :style="{ height }">
        <div
          v-for="row in rows"
          :key="String(row.key)"
          class="log-line"
          :class="{ 'log-stderr': lines[row.index]?.stream === 'stderr' }"
          :style="{ transform: `translateY(${row.start}px)` }"
        >
          <span
            v-for="(segment, index) in pieces.get(lines[row.index]?.id ?? -1) ?? []"
            :key="index"
            :class="segment.classes"
          >{{ segment.text }}</span>
        </div>
      </div>
    </div>
    <BButton
      v-if="!following"
      variant="secondary"
      size="sm"
      class="log-to-end"
      :aria-controls="id"
      @click="toEnd"
    >
      {{ t("vue.logview.to_end") }}
    </BButton>
  </div>
</template>
