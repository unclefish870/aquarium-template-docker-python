<script setup lang="ts">
// The page "About" (LIC-01), for everyone: the program's banner as its head, its name, version and license, the
// Aquarium template it is built with and the Python it runs on. The banner is a picture for the eyes only; the
// program's name beside it is the heading screen readers hear. Its font grows with the card's width, so that every
// line fits on a phone too, without scrolling or a break.
import { useQuery } from "@pinia/colada";
import { BAlert } from "bootstrap-vue-next";
import { computed } from "vue";
import { about, keys } from "../../api/generated";
import KeyValueGrid, { type KeyValue } from "../../components/KeyValueGrid.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem } from "../feedback";
import { useTexts } from "../session";

const { t } = useTexts();
const query = useQuery({ key: keys.about(), query: ({ signal }) => about({ signal }) });
const info = computed(() => query.data.value);
/**
 * The banner's size: as large as the card's width lets the widest line fit, a character of Geist Mono being 0.6 of
 * its size wide, and no larger than 1.25rem on a wide screen.
 */
const size = computed(() => {
  const columns = Math.max(1, ...(info.value?.banner.split("\n").map((line) => line.length) ?? []));
  return `min(1.25rem, ${(100 / columns / 0.6).toFixed(3)}cqi)`;
});
const facts = computed<KeyValue[]>(() => {
  const found = info.value;
  if (found === undefined) {
    return [];
  }
  return [
    { key: "version", label: t("vue.about.version"), value: found.version },
    { key: "license", label: t("vue.about.license"), value: found.license || t("vue.about.no_license") },
    { key: "aquarium", label: t("vue.about.aquarium"), value: found.aquarium.version },
    { key: "python", label: t("vue.about.python"), value: found.python },
    { key: "architecture", label: t("vue.about.architecture"), value: found.architecture },
    ...(found.repository ? [{ key: "repository", label: t("vue.about.repository"), value: found.repository }] : []),
  ];
});
</script>

<template>
  <PageHeader :title="t('vue.about.title')" />
  <BAlert v-if="query.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.about.failed") }} {{ problem(query.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="query.isPending.value" :widths="[8, 6, 7]" />
  <div v-else-if="info" class="vstack gap-3">
    <section class="card">
      <div class="card-body">
        <div class="about-banner">
          <pre aria-hidden="true" :style="{ fontSize: size }">{{ info.banner }}</pre>
        </div>
        <h2 class="mt-3 mb-1">
          {{ info.name }}
        </h2>
        <p v-if="info.description" class="text-secondary mb-0">
          {{ info.description }}
        </p>
      </div>
    </section>
    <section class="card">
      <div class="card-body">
        <KeyValueGrid :items="facts">
          <template #value="{ item }">
            <a v-if="item.key === 'repository'" :href="String(item.value)" rel="noopener">{{ item.value }}</a>
            <template v-else>
              {{ item.value }}
            </template>
          </template>
        </KeyValueGrid>
      </div>
      <div class="card-footer">
        {{ t("vue.about.built_with") }}
        <a :href="info.aquarium.repository" rel="noopener">Aquarium</a>
        {{ t("vue.about.template", { license: info.aquarium.license, copyright: info.aquarium.copyright }) }}
      </div>
    </section>
  </div>
</template>
