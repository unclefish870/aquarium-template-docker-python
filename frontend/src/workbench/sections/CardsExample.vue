<script setup lang="ts">
// Figures and tiles (STK-02): StatCard for a figure with its label and hint, its edge in a tone when it needs
// attention; TileCard for a tile that leads somewhere, with an edge and a ribbon.
import StatCard from "../../components/StatCard.vue";
import TileCard from "../../components/TileCard.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
</script>

<template>
  <div class="row g-2">
    <div class="col-sm-6">
      <StatCard :label="t('vue.workbench.sample.jobs')" :value="1284" :hint="t('vue.workbench.sample.today')" />
    </div>
    <div class="col-sm-6">
      <StatCard
        :label="t('vue.workbench.sample.memory')"
        :value="0.87"
        :format="{ style: 'percent' }"
        status="warning"
        :hint="t('vue.workbench.sample.high')"
      />
    </div>
    <div class="col-sm-6">
      <TileCard :title="t('vue.workbench.sample.tile')" status="success" :ribbon="t('vue.workbench.sample.new')">
        {{ t("vue.workbench.sample.tile_text") }}
      </TileCard>
    </div>
    <div class="col-sm-6">
      <TileCard :title="t('vue.workbench.sample.tile')" status="danger" status-side="start">
        {{ t("vue.workbench.sample.tile_text") }}
      </TileCard>
    </div>
  </div>
</template>
