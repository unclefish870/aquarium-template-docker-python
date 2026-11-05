<script setup lang="ts">
// The workbench (UI-12), only in a build of the dev container: every design token, the contrast of the colours on
// top of each other, and one section for every tool of the package with a live example and its rule of use. The
// contents beside the sections lead to each; a search narrows them to the sections whose name, tool or rule has the
// words. Agents and users check new components against it, and the interface tests check every section.
import { BFormInput } from "bootstrap-vue-next";
import { computed, ref, useId } from "vue";
import PageHeader from "../app/frame/PageHeader.vue";
import { useTexts } from "../app/session";
import { GROUPS, SECTIONS, type Section } from "./sections";
import WorkbenchSection from "./WorkbenchSection.vue";
import "./workbench.scss";

const { t } = useTexts();
const search = ref("");
const searchId = useId();

const title = (section: Section) => t(`vue.workbench.section.${section.id}.title`);
const shown = computed(() => {
  const words = search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return SECTIONS.filter((section) => {
    const text = [title(section), section.tool, t(`vue.workbench.section.${section.id}.rule`)]
      .join(" ")
      .toLocaleLowerCase();
    return words.every((word) => text.includes(word));
  });
});
const groups = computed(() =>
  GROUPS.map((group) => ({ group, sections: shown.value.filter((section) => section.group === group) })).filter(
    (entry) => entry.sections.length > 0,
  ),
);
</script>

<template>
  <PageHeader :title="t('vue.workbench.title')" />
  <p class="text-secondary">
    {{ t("vue.workbench.intro") }}
  </p>
  <div class="row g-3">
    <nav class="col-lg-3" :aria-label="t('vue.workbench.contents')">
      <div class="workbench-contents vstack gap-3">
        <div>
          <label class="form-label" :for="searchId">{{ t("vue.workbench.search") }}</label>
          <BFormInput
            :id="searchId"
            v-model="search"
            type="search"
            autocomplete="off"
          />
        </div>
        <div v-for="entry in groups" :key="entry.group">
          <p class="mb-1">
            <strong>{{ t(`vue.workbench.group.${entry.group}`) }}</strong>
          </p>
          <ul class="list-unstyled mb-0">
            <li v-for="section in entry.sections" :key="section.id">
              <a :href="`#${section.id}`">{{ title(section) }}</a>
            </li>
          </ul>
        </div>
      </div>
    </nav>
    <div class="col-lg-9 vstack gap-4">
      <p v-if="shown.length === 0" class="mb-0" role="status">
        {{ t("vue.workbench.none") }}
      </p>
      <WorkbenchSection v-for="section in shown" :key="section.id" :section="section" />
    </div>
  </div>
</template>
