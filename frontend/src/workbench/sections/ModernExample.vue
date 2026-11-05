<script setup lang="ts">
// The modern layer (UI-11, styles/_modern.scss): a button that gives way when pressed, a tile that lifts with its
// border in the accent's gradient, a shimmering skeleton, the dot grid behind an empty state, and toasts that stack
// into a deck. The glass is the bar above, with this page scrolling under it.
import { Inbox, Layers } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import EmptyState from "../../components/EmptyState.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import TileCard from "../../components/TileCard.vue";
import { useFeedback } from "../../app/feedback";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const feedback = useFeedback();

function stack(): void {
  for (const number of [1, 2, 3]) {
    feedback.notify(t("vue.workbench.sample.stacked", { number }), "info");
  }
}
</script>

<template>
  <div class="vstack gap-3">
    <div class="btn-list">
      <BButton variant="primary">
        {{ t("vue.workbench.sample.press") }}
      </BButton>
      <BButton variant="outline-secondary" @click="stack">
        <Layers class="icon" aria-hidden="true" />
        {{ t("vue.workbench.sample.stack") }}
      </BButton>
    </div>
    <TileCard :title="t('vue.workbench.sample.tile')" :to="{ hash: '#modern' }">
      {{ t("vue.workbench.sample.lift") }}
    </TileCard>
    <SkeletonLines :widths="[9, 6]" />
    <EmptyState :title="t('vue.workbench.sample.empty')" :icon="Inbox" />
  </div>
</template>
