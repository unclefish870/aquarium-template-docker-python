<script setup lang="ts">
// Panes side by side whose sizes the user sets (block panes, STK-02): splitpanes in one wrapper, for list and detail
// or log and controls. A splitter is dragged with the pointer or moved with the arrow keys (splitpanes' own
// `keyboardStep`); the wrapper names every splitter after the panes it divides and gives it its value, so that a
// screen reader says where it stands (UI-14). The sizes are a comfort of the device, kept in the browser by the
// split's name (STK-04), never on the server. A narrow screen stacks the panes, without splitters. splitpanes sets
// the sizes through the CSSOM (element.style), which the CSP allows; with reduced motion nothing slides.
import { useMediaQuery, useStorage } from "@vueuse/core";
import { Pane, Splitpanes, type SplitpanesResizedPayload } from "splitpanes";
import { computed, nextTick, onMounted, ref, useId, watch } from "vue";
import { useTexts } from "../app/session";
import "./panes.scss";

/** One pane: its name for the splitters, and its size in percent of the split. */
interface PaneSpec {
  id: string;
  label: string;
  /** The size without a stored one; the panes without it share what is left. */
  size?: number;
  min?: number;
  max?: number;
}

const props = withDefaults(
  defineProps<{
    /** The split's name: the sizes are kept under it. */
    name: string;
    panes: PaneSpec[];
    /** Panes on top of each other instead of side by side. */
    horizontal?: boolean;
    /** The narrowest screen that still shows the panes side by side. */
    wide?: string;
  }>(),
  { horizontal: false, wide: "(min-width: 768px)" },
);
defineSlots<Record<string, (props: { pane: PaneSpec }) => unknown>>();

/** Percent the arrow keys move a splitter. */
const STEP = 5;

const { t } = useTexts();
const id = useId();
const root = ref<HTMLElement | null>(null);
const side = useMediaQuery(() => props.wide);
const stored = useStorage<Record<string, number>>(`aquarium.panes.${props.name}`, {});

/** The size of a pane: the stored one while it is in bounds, else its own. */
/**
 * The size of every pane: the stored one while it is in bounds and all of them are kept, else its own, and the panes
 * without one share what is left. Every pane gets a size: splitpanes 4.1 shares the rest wrongly when only some have
 * one.
 */
const sizes = computed(() => {
  const kept = props.panes.map((pane) => stored.value[pane.id]);
  const fits = kept.every(
    (size, index) =>
      size !== undefined &&
      Number.isFinite(size) &&
      size >= (props.panes[index]?.min ?? 0) &&
      size <= (props.panes[index]?.max ?? 100),
  );
  if (fits) {
    return kept as number[];
  }
  const given = props.panes.reduce((sum, pane) => sum + (pane.size ?? 0), 0);
  const open = props.panes.filter((pane) => pane.size === undefined).length;
  const share = open > 0 ? Math.max(100 - given, 0) / open : 0;
  return props.panes.map((pane) => pane.size ?? share);
});

/** Keeps the sizes and names the splitters again. */
function resized({ panes }: SplitpanesResizedPayload): void {
  stored.value = Object.fromEntries(props.panes.map((pane, index) => [pane.id, round(panes[index]?.size)]));
  void nameSplitters();
}

function round(size: number | undefined): number {
  return Math.round((size ?? 0) * 10) / 10;
}

/**
 * Names each splitter after the panes it divides and gives it its value, the size of the pane before it. splitpanes
 * makes the splitters itself, as `role="separator"` with `tabindex`; their name and value are this wrapper's.
 */
async function nameSplitters(): Promise<void> {
  await nextTick();
  const splitters = root.value?.querySelectorAll<HTMLElement>(":scope > .splitpanes > .splitpanes__splitter") ?? [];
  splitters.forEach((splitter, index) => {
    const before = props.panes[index];
    const after = props.panes[index + 1];
    if (before === undefined || after === undefined) {
      return;
    }
    const size = stored.value[before.id] ?? sizes.value[index];
    splitter.setAttribute("aria-label", t("vue.panes.splitter", { before: before.label, after: after.label }));
    splitter.setAttribute("aria-controls", `${id}-${before.id}`);
    splitter.setAttribute("aria-valuemin", String(before.min ?? 0));
    splitter.setAttribute("aria-valuemax", String(before.max ?? 100));
    if (size !== undefined) {
      splitter.setAttribute("aria-valuenow", String(Math.round(size)));
    }
  });
}

onMounted(() => void nameSplitters());
watch([side, () => props.panes, () => props.horizontal], () => void nameSplitters());
</script>

<template>
  <div ref="root" class="pane-split" :class="{ 'pane-split-stacked': !side }">
    <Splitpanes
      v-if="side"
      :horizontal="horizontal"
      :keyboard-step="STEP"
      :maximize-panes="false"
      @ready="nameSplitters"
      @resized="resized"
    >
      <Pane
        v-for="(pane, index) in panes"
        :id="`${id}-${pane.id}`"
        :key="pane.id"
        :size="sizes[index]"
        :min-size="pane.min ?? 0"
        :max-size="pane.max ?? 100"
        role="region"
        :aria-label="pane.label"
      >
        <slot :name="pane.id" :pane="pane" />
      </Pane>
    </Splitpanes>
    <div v-else class="vstack gap-3">
      <section v-for="pane in panes" :key="pane.id" :aria-label="pane.label">
        <slot :name="pane.id" :pane="pane" />
      </section>
    </div>
  </div>
</template>
