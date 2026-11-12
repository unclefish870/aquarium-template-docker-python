<script setup lang="ts">
// Every design token of ui.json with its light and dark value; a colour with its swatch in each (UI-11, UI-12).
import { BAlert } from "bootstrap-vue-next";
import { computed } from "vue";
import { useTexts } from "../../app/session";
import SkeletonLines from "../../components/SkeletonLines.vue";
import { isColor, useWorkbenchData } from "../data";
import { vScrollable } from "../../components/scrolling";

const { t } = useTexts();
const query = useWorkbenchData();
const data = computed(() => query.data.value ?? null);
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
  <div v-else v-scrollable class="table-responsive">
    <table class="table table-vcenter mb-0">
      <thead>
        <tr>
          <th scope="col">
            {{ t("vue.workbench.token.name") }}
          </th>
          <th scope="col">
            {{ t("vue.workbench.light") }}
          </th>
          <th scope="col">
            {{ t("vue.workbench.dark") }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="token in data.tokens" :key="token.name">
          <td>
            <code>--{{ token.name }}</code>
          </td>
          <td>
            <span v-if="isColor(token.name)" class="workbench-swatch me-2" :style="{ background: token.light }" />
            <code>{{ token.light }}</code>
          </td>
          <td>
            <template v-if="token.dark">
              <span class="workbench-swatch me-2" :style="{ background: token.dark }" />
              <code>{{ token.dark }}</code>
            </template>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
