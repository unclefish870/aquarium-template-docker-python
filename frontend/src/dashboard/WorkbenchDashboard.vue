<script setup lang="ts">
// The workbench's section (UI-12). Tiles arranged on DashboardGrid (block dashboard): moved by their handle and
// resized at their corner, or picked up with Space and moved with the arrow keys, resized with Shift; every step is
// announced. The layout is the signed-in account's, stored on the server under the name `workbench` (`edit layout`),
// and the button puts the tiles back in their order (`del layout`).
import { BButton } from "bootstrap-vue-next";
import { computed } from "vue";
import { useTexts } from "../app/session";
import { demo } from "../workbench/demo";
import DashboardGrid from "./DashboardGrid.vue";
import { type Tile, useDashboardLayout } from "./layout";

const { t, language } = useTexts();
const dashboard = useDashboardLayout("workbench");
const figures = computed<Record<string, number>>(() => {
  const faker = demo(language.value, 71);
  return {
    jobs: faker.number.int({ min: 3, max: 40 }),
    running: faker.number.int({ min: 0, max: 4 }),
    today: faker.number.int({ min: 10, max: 200 }),
    memory: faker.number.int({ min: 20, max: 90 }),
  };
});
const tiles = computed<Tile[]>(() => [
  { id: "jobs", title: t("vue.workbench.sample.tile_jobs"), w: 3, h: 2, minW: 2, minH: 2 },
  { id: "running", title: t("vue.workbench.sample.tile_running"), w: 3, h: 2, minW: 2, minH: 2 },
  { id: "today", title: t("vue.workbench.sample.tile_today"), w: 3, h: 2, minW: 2, minH: 2 },
  { id: "memory", title: t("vue.workbench.sample.tile_memory"), w: 3, h: 2, minW: 2, minH: 2 },
]);
</script>

<template>
  <div class="vstack gap-2">
    <div>
      <BButton
        variant="outline-secondary"
        size="sm"
        :disabled="dashboard.busy.value"
        @click="dashboard.reset"
      >
        {{ t("vue.dashboard.reset") }}
      </BButton>
    </div>
    <DashboardGrid
      v-if="dashboard.ready.value"
      :label="t('vue.workbench.sample.tiles')"
      :tiles="tiles"
      :layout="dashboard.layout.value"
      @change="dashboard.change"
    >
      <template #tile="{ tile }">
        <div class="h1 mb-0">
          {{ figures[tile.id] }}
        </div>
      </template>
    </DashboardGrid>
  </div>
</template>
