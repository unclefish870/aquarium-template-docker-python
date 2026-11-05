<script setup lang="ts">
// One section of the workbench (UI-12): the tool's name as the heading, the tool and its building block, the rule of
// use, and the live example; an example for both schemes twice, in a light and a dark pane side by side.
import { useTexts } from "../app/session";
import type { Section } from "./sections";

const props = defineProps<{ section: Section }>();

const { t } = useTexts();
const key = `vue.workbench.section.${props.section.id}`;
const schemes = ["light", "dark"] as const;
</script>

<template>
  <section :id="section.id" class="card" :aria-labelledby="`${section.id}-title`">
    <div class="card-header">
      <div>
        <h2 :id="`${section.id}-title`" class="card-title">
          {{ t(`${key}.title`) }}
        </h2>
        <p class="text-secondary small mb-0">
          <code>{{ section.tool }}</code>
          <template v-if="section.block">
            · {{ t("vue.workbench.block", { name: section.block }) }}
          </template>
        </p>
      </div>
    </div>
    <div class="card-body vstack gap-3">
      <p class="mb-0">
        <strong>{{ t("vue.workbench.rule") }}</strong> {{ t(`${key}.rule`) }}
      </p>
      <div v-if="section.schemes" class="row g-3">
        <div v-for="scheme in schemes" :key="scheme" class="col-xl-6">
          <div class="workbench-pane vstack gap-2" :data-bs-theme="scheme">
            <p class="text-secondary small mb-0">
              {{ t(`vue.workbench.${scheme}`) }}
            </p>
            <component :is="section.example" />
          </div>
        </div>
      </div>
      <component :is="section.example" v-else />
    </div>
  </section>
</template>
