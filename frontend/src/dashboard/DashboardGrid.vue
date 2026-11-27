<script setup lang="ts">
// An arrangeable dashboard (block dashboard, STK-02): tiles the user moves and resizes on a grid of twelve columns.
// GridStack owns the tile frames, the one exception of STK-04 besides the Swagger UI of external-access: it places them, drags them by their
// handle and resizes them at their corner, and puts them in the DOM in the order they show, so that the keyboard
// goes through them as the eye does; Vue renders everything inside a frame and never binds anything on a frame that
// GridStack changes. GridStack places through CSS variables on the CSSOM (element.style), which the CSP allows.
// The keyboard does the same (UI-14): the handle is a toggle button; Space or Enter picks the tile up, the arrow keys
// move it by a cell, with Shift they change its size, Space or Enter puts it down, Escape puts it back, and leaving
// the handle puts it down where it is. Every step is announced in a live region. A narrow screen shows the tiles as
// one column in their order, without moving. The view stores the layout (`layout.ts`); this component only reports
// every change.
import { GripVertical } from "@lucide/vue";
import { useMediaQuery, usePreferredReducedMotion } from "@vueuse/core";
import { type GridItemHTMLElement, GridStack, type GridStackWidget } from "gridstack";
import { nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from "vue";
import { useTexts } from "../app/session";
import "./dashboard.scss";
import { arrange, COLUMNS, type Place, samePlaces, type Tile } from "./layout";

const props = defineProps<{
  /** The dashboard's accessible name. */
  label: string;
  tiles: Tile[];
  /** The stored layout; a tile without a place goes after the others. */
  layout: Place[];
}>();
const emit = defineEmits<{
  /** The user moved or resized a tile: the places of all tiles. */
  change: [places: Place[]];
}>();
defineSlots<{ tile?(props: { tile: Tile }): unknown }>();

/** The height of a cell in pixels, and the gap around a tile. */
const CELL = 80;
const GAP = "0.5rem";

const { t } = useTexts();
const id = useId();
const root = ref<HTMLElement | null>(null);
const wide = useMediaQuery("(min-width: 768px)");
const motion = usePreferredReducedMotion();
const frames = new Map<string, GridItemHTMLElement>();
/** The tile picked up by keyboard and where it stood. */
const picked = ref<{ id: string; from: Place } | null>(null);
const said = ref("");
let grid: GridStack | null = null;
/** While a layout from outside is put in place, its changes are no change of the user's. */
let applying = false;

function frame(key: string) {
  return (element: unknown) => {
    if (element instanceof HTMLElement) {
      frames.set(key, element as GridItemHTMLElement);
    } else {
      frames.delete(key);
    }
  };
}

/** The places of all tiles as the grid has them now. */
function places(): Place[] {
  const widgets = (grid?.save(false) ?? []) as GridStackWidget[];
  return widgets.flatMap((widget) =>
    widget.id === undefined
      ? []
      : [{ id: String(widget.id), x: widget.x ?? 0, y: widget.y ?? 0, w: widget.w ?? 1, h: widget.h ?? 1 }],
  );
}

function placeOf(key: string): Place | undefined {
  const node = frames.get(key)?.gridstackNode;
  return node === undefined
    ? undefined
    : { id: key, x: node.x ?? 0, y: node.y ?? 0, w: node.w ?? 1, h: node.h ?? 1 };
}

function titleOf(key: string): string {
  return props.tiles.find((tile) => tile.id === key)?.title ?? key;
}

type Step = "picked" | "moved" | "resized" | "dropped" | "cancelled";

function say(step: Step, key: string): void {
  const at = placeOf(key);
  if (at !== undefined) {
    said.value = t(`vue.dashboard.${step}`, {
      name: titleOf(key),
      column: at.x + 1,
      row: at.y + 1,
      width: at.w,
      height: at.h,
      cells: at.w * at.h, // the word for the cells takes the form of their number
    });
  }
}

/** Puts every tile at its place in one go, from the top left, so that none pushes another out of its place. */
function apply(all: readonly Place[]): void {
  if (grid === null) {
    return;
  }
  applying = true;
  grid.batchUpdate();
  for (const one of [...all].sort((a, b) => a.y - b.y || a.x - b.x)) {
    const element = frames.get(one.id);
    if (element !== undefined) {
      grid.update(element, { x: one.x, y: one.y, w: one.w, h: one.h });
    }
  }
  grid.batchUpdate(false);
  applying = false;
}

/** The grid as wide as the screen allows: twelve columns to arrange, or one to read. */
function fit(): void {
  if (grid === null) {
    return;
  }
  const columns = wide.value ? COLUMNS : 1;
  if (grid.getColumn() !== columns) {
    applying = true;
    grid.column(columns, "list");
    applying = false;
  }
  grid.enableMove(wide.value);
  grid.enableResize(wide.value);
}

onMounted(() => {
  if (root.value === null) {
    return;
  }
  const made = GridStack.init(
    {
      column: COLUMNS,
      cellHeight: CELL,
      margin: GAP,
      animate: motion.value !== "reduce",
      handle: ".dashboard-handle",
      resizable: { handles: "se" },
    },
    root.value,
  );
  if (made === null) {
    return;
  }
  grid = made;
  apply(arrange(props.tiles, props.layout));
  made.on("change", () => {
    if (!applying && grid?.getColumn() === COLUMNS) {
      emit("change", places());
    }
  });
  fit();
});

onBeforeUnmount(() => {
  grid?.destroy(false);
  grid = null;
});

watch(wide, fit);
watch(motion, (now) => grid?.setAnimation(now !== "reduce"));

// A layout from outside, such as one reset to the tiles' order, moves the tiles; the echo of the user's own change
// is the grid's layout already and changes nothing.
watch(
  () => props.layout,
  (now) => {
    if (grid !== null && grid.getColumn() === COLUMNS && !samePlaces(arrange(props.tiles, now), places())) {
      apply(arrange(props.tiles, now));
    }
  },
);

// A tile that goes leaves the grid before Vue removes its frame; a new one joins once Vue has drawn it.
watch(
  () => props.tiles.map((tile) => tile.id),
  async (now, before) => {
    for (const key of before.filter((one) => !now.includes(one))) {
      const element = frames.get(key);
      if (element !== undefined) {
        grid?.removeWidget(element, false);
      }
    }
    await nextTick();
    for (const key of now.filter((one) => !before.includes(one))) {
      const element = frames.get(key);
      if (element !== undefined && element.gridstackNode === undefined) {
        grid?.makeWidget(element);
      }
    }
  },
);

function toggle(key: string): void {
  if (picked.value?.id === key) {
    putDown(key);
    return;
  }
  const at = placeOf(key);
  if (at !== undefined) {
    picked.value = { id: key, from: at };
    say("picked", key);
  }
}

function putDown(key: string): void {
  picked.value = null;
  say("dropped", key);
}

const MOVES: Readonly<Record<string, [number, number]>> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

function onKey(event: KeyboardEvent, key: string): void {
  const from = picked.value;
  const element = frames.get(key);
  const at = placeOf(key);
  if (from?.id !== key || element === undefined || at === undefined || grid === null) {
    return;
  }
  if (event.key === "Escape") {
    event.preventDefault();
    grid.update(element, { x: from.from.x, y: from.from.y, w: from.from.w, h: from.from.h });
    picked.value = null;
    say("cancelled", key);
    return;
  }
  const step = MOVES[event.key];
  if (step === undefined) {
    return;
  }
  event.preventDefault();
  const [dx, dy] = step;
  if (event.shiftKey) {
    const tile = props.tiles.find((one) => one.id === key);
    const w = Math.min(Math.max(at.w + dx, tile?.minW ?? 1), COLUMNS - at.x);
    const h = Math.max(at.h + dy, tile?.minH ?? 1);
    grid.update(element, { w, h });
    say("resized", key);
  } else {
    const x = Math.min(Math.max(at.x + dx, 0), COLUMNS - at.w);
    const y = Math.max(at.y + dy, 0);
    grid.update(element, { x, y });
    say("moved", key);
  }
}

function onLeave(key: string): void {
  if (picked.value?.id === key) {
    putDown(key);
  }
}
</script>

<template>
  <div class="dashboard-grid" :class="{ 'dashboard-narrow': !wide }">
    <p :id="`${id}-how`" class="visually-hidden">
      {{ t("vue.dashboard.how") }}
    </p>
    <div
      ref="root"
      class="grid-stack"
      role="list"
      :aria-label="label"
    >
      <div
        v-for="tile in tiles"
        :key="tile.id"
        :ref="frame(tile.id)"
        class="grid-stack-item"
        role="listitem"
        :gs-id="tile.id"
        :gs-w="tile.w"
        :gs-h="tile.h"
        :gs-min-w="tile.minW"
        :gs-min-h="tile.minH"
      >
        <section
          class="grid-stack-item-content card"
          :class="{ 'dashboard-picked': picked?.id === tile.id }"
          :aria-labelledby="`${id}-${tile.id}`"
        >
          <div class="card-header">
            <button
              type="button"
              class="btn btn-link btn-sm dashboard-handle"
              :aria-label="t('vue.dashboard.handle', { name: tile.title })"
              :aria-pressed="picked?.id === tile.id"
              :aria-describedby="`${id}-how`"
              @click="toggle(tile.id)"
              @keydown="onKey($event, tile.id)"
              @blur="onLeave(tile.id)"
            >
              <GripVertical class="icon" aria-hidden="true" />
            </button>
            <h3 :id="`${id}-${tile.id}`" class="card-title">
              {{ tile.title }}
            </h3>
          </div>
          <div class="card-body">
            <slot name="tile" :tile="tile" />
          </div>
        </section>
      </div>
    </div>
    <p class="visually-hidden" aria-live="assertive" aria-atomic="true">
      {{ said }}
    </p>
  </div>
</template>
