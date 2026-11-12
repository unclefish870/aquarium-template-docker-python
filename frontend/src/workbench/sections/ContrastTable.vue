<script setup lang="ts">
// The colours the interface puts on top of each other (UI-14), in each scheme: the WCAG ratio as the program's start
// check computes it, against the pair's minimum, and beside it the APCA contrast Lc with the text it carries. WCAG
// decides; APCA shows where a pair that passes is still weak for small text.
import { BAlert } from "bootstrap-vue-next";
import { computed } from "vue";
import StatusBadge from "../../components/StatusBadge.vue";
import { useTexts } from "../../app/session";
import SkeletonLines from "../../components/SkeletonLines.vue";
import { apca, level, useWorkbenchData } from "../data";
import { vScrollable } from "../../components/scrolling";

// WCAG's minimum for text; the pairs below it are for what is no text (1.4.11).
const TEXT = 4.5;
const { t, format } = useTexts();
const query = useWorkbenchData();
const data = computed(() => query.data.value ?? null);
const pairs = computed(() =>
  (data.value?.contrasts ?? []).map((pair) => {
    const lc = apca(pair.front, pair.back);
    return { ...pair, lc, level: level(lc) };
  }),
);
</script>

<template>
  <SkeletonLines v-if="query.isPending.value" :widths="[9, 7, 8]" />
  <BAlert
    v-else-if="data === null"
    :model-value="true"
    variant="warning"
    class="mb-0"
  >
    {{ t("vue.workbench.missing") }}
  </BAlert>
  <template v-else>
    <p class="mb-0">
      {{ t("vue.workbench.contrast.intro") }}
    </p>
    <div v-scrollable class="table-responsive">
      <table class="table table-vcenter mb-0">
        <thead>
          <tr>
            <th scope="col">
              {{ t("vue.workbench.contrast.front") }}
            </th>
            <th scope="col">
              {{ t("vue.workbench.contrast.back") }}
            </th>
            <th scope="col">
              {{ t("vue.workbench.contrast.scheme") }}
            </th>
            <th scope="col">
              {{ t("vue.workbench.contrast.sample") }}
            </th>
            <th scope="col">
              {{ t("vue.workbench.contrast.wcag") }}
            </th>
            <th scope="col">
              {{ t("vue.workbench.contrast.apca") }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="pair in pairs" :key="`${pair.scheme} ${pair.foreground} ${pair.background}`">
            <td>
              <code>{{ pair.foreground }}</code>
            </td>
            <td>
              <code>{{ pair.background }}</code>
            </td>
            <td>{{ t(`vue.workbench.${pair.scheme}`) }}</td>
            <td>
              <!-- A pair for text shows letters; one for borders, the focus ring or charts (3:1) a frame. -->
              <span
                v-if="pair.minimum >= TEXT"
                class="workbench-sample"
                :style="{ color: pair.front, background: pair.back }"
                aria-hidden="true"
              >
                Aa
              </span>
              <span
                v-else
                class="workbench-sample workbench-sample-frame"
                :style="{ borderColor: pair.front, background: pair.back }"
                aria-hidden="true"
              />
            </td>
            <td>
              <StatusBadge
                :tone="pair.sufficient ? 'success' : 'danger'"
                :label="
                  t('vue.workbench.contrast.ratio', { ratio: format(pair.ratio), minimum: format(pair.minimum) })
                "
              />
            </td>
            <td>
              {{ t("vue.workbench.contrast.lc", { lc: Math.round(pair.lc) }) }}
              <span class="text-secondary">· {{ t(`vue.workbench.level.${pair.level}`) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>
