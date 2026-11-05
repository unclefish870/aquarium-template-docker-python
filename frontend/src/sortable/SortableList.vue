<script setup lang="ts" generic="T">
// A list the user puts in order (block sortable, STK-02): useSortable of @vueuse/integrations on SortableJS, dragged
// by a handle, so that the rest of an entry stays selectable and clickable. The handle is a toggle button for the
// keyboard and screen readers (UI-14): Space or Enter picks the entry up, the arrow keys, Home and End move it, Space
// or Enter puts it down, Escape puts it back where it was; leaving the handle puts it down where it is. Every step is
// announced in a live region. SortableJS moves the entries through the CSSOM (element.style), which the CSP allows,
// on the spring of the modern layer; with reduced motion nothing slides.
import { GripVertical } from "@lucide/vue";
import { usePreferredReducedMotion } from "@vueuse/core";
import { moveArrayElement, useSortable } from "@vueuse/integrations/useSortable";
import { computed, nextTick, ref, useId, watch } from "vue";
import { useTexts } from "../app/session";
import "./sortable.scss";

const items = defineModel<T[]>({ required: true });
const props = defineProps<{
  /** The list's accessible name. */
  label: string;
  /** An entry's name in the handle's label and in the announcements. */
  name: (item: T) => string;
  /** An entry's key, the same for as long as the entry lives. */
  itemKey: (item: T) => string | number;
}>();
const emit = defineEmits<{
  /** An entry has been put down at a new place, by pointer or keyboard. */
  moved: [item: T, from: number, to: number];
}>();
defineSlots<{ default?(props: { item: T; index: number }): unknown }>();

const { t } = useTexts();
const id = useId();
const list = ref<HTMLElement | null>(null);
const handles = new Map<string | number, HTMLButtonElement>();
const motion = usePreferredReducedMotion();
/** The entry picked up by keyboard: its key and the place it came from. */
const picked = ref<{ key: string | number; from: number } | null>(null);
const said = ref("");
/** While an entry moves, Vue may take its handle out of the page for a moment: that is no leaving. */
let moving = false;

const count = computed(() => items.value.length);

function say(key: "picked" | "moved" | "dropped" | "cancelled", item: T, index: number): void {
  said.value = t(`vue.sortable.${key}`, {
    name: props.name(item),
    position: index + 1,
    count: count.value,
  });
}

/** The time of a slide in milliseconds, from the token `duration-spring`; none with reduced motion. */
function slide(): number {
  if (motion.value === "reduce") {
    return 0;
  }
  const value = getComputedStyle(document.documentElement).getPropertyValue("--duration-spring").trim();
  const seconds = Number.parseFloat(value);
  return Number.isFinite(seconds) ? Math.round(value.endsWith("ms") ? seconds : seconds * 1000) : 0;
}

const sortable = useSortable(list, items, {
  handle: ".sortable-handle",
  animation: slide(),
  easing: getComputedStyle(document.documentElement).getPropertyValue("--ease-spring").trim() || undefined,
  chosenClass: "sortable-chosen",
  ghostClass: "sortable-ghost",
  dragClass: "sortable-drag",
  onStart: () => {
    picked.value = null;
  },
  onUpdate: (event) => {
    const { oldIndex: from, newIndex: to } = event;
    if (from === undefined || to === undefined) {
      return;
    }
    const item = items.value[from];
    moveArrayElement(items, from, to, event);
    if (item !== undefined) {
      say("dropped", item, to);
      emit("moved", item, from, to);
    }
  },
});
watch(motion, () => sortable.option("animation", slide()));

function handle(key: string | number) {
  return (element: unknown) => {
    if (element instanceof HTMLButtonElement) {
      handles.set(key, element);
    } else {
      handles.delete(key);
    }
  };
}

/** Moves the picked entry from one place to another and keeps the focus on its handle. */
async function move(from: number, to: number): Promise<void> {
  const item = items.value[from];
  if (item === undefined || to < 0 || to >= count.value || to === from) {
    return;
  }
  const next = [...items.value];
  next.splice(from, 1);
  next.splice(to, 0, item);
  moving = true;
  items.value = next;
  await nextTick();
  handles.get(props.itemKey(item))?.focus();
  moving = false;
}

function toggle(item: T, index: number): void {
  const key = props.itemKey(item);
  if (picked.value?.key === key) {
    put(item, index);
    return;
  }
  picked.value = { key, from: index };
  say("picked", item, index);
}

function put(item: T, index: number): void {
  const from = picked.value?.from;
  picked.value = null;
  say("dropped", item, index);
  if (from !== undefined && from !== index) {
    emit("moved", item, from, index);
  }
}

async function onKey(event: KeyboardEvent, item: T, index: number): Promise<void> {
  if (picked.value?.key !== props.itemKey(item)) {
    return;
  }
  const targets: Record<string, number> = {
    ArrowUp: index - 1,
    ArrowLeft: index - 1,
    ArrowDown: index + 1,
    ArrowRight: index + 1,
    Home: 0,
    End: count.value - 1,
    Escape: picked.value.from,
  };
  const to = targets[event.key];
  if (to === undefined) {
    return;
  }
  event.preventDefault();
  const bounded = Math.min(Math.max(to, 0), count.value - 1);
  await move(index, bounded);
  if (event.key === "Escape") {
    picked.value = null;
    say("cancelled", item, bounded);
  } else {
    say("moved", item, bounded);
  }
}

function onLeave(item: T, index: number): void {
  if (!moving && picked.value?.key === props.itemKey(item)) {
    put(item, index);
  }
}
</script>

<template>
  <div class="sortable-list">
    <p :id="`${id}-how`" class="visually-hidden">
      {{ t("vue.sortable.how") }}
    </p>
    <ul ref="list" class="list-group" :aria-label="label">
      <li
        v-for="(item, index) in items"
        :key="itemKey(item)"
        class="list-group-item d-flex align-items-center gap-2"
        :class="{ 'sortable-picked': picked?.key === itemKey(item) }"
      >
        <button
          :ref="handle(itemKey(item))"
          type="button"
          class="btn btn-link btn-sm sortable-handle"
          :aria-label="t('vue.sortable.handle', { name: name(item) })"
          :aria-pressed="picked?.key === itemKey(item)"
          :aria-describedby="`${id}-how`"
          @click="toggle(item, index)"
          @keydown="onKey($event, item, index)"
          @blur="onLeave(item, index)"
        >
          <GripVertical class="icon" aria-hidden="true" />
        </button>
        <div class="flex-grow-1">
          <slot :item="item" :index="index" />
        </div>
      </li>
    </ul>
    <p class="visually-hidden" aria-live="assertive" aria-atomic="true">
      {{ said }}
    </p>
  </div>
</template>
