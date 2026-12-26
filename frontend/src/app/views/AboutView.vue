<script setup lang="ts">
// The page "About" (LIC-01), for everyone: the program's banner as its head, its name, version and license, the
// Aquarium template it is built with and the Python it runs on. The banner is a picture for the eyes only; the
// program's name beside it is the heading screen readers hear. Its font grows with the card's width, so that every
// line fits on a phone too, without scrolling or a break. Below it stand what the last start of the program recorded
// (DAT-07), read from `status`, and the searchable directory of shipped third-party components and licenses from
// the reference document (LIC-01, LIC-05); from about 200 of them only the rows in view are drawn (STK-02).
import { useQuery } from "@pinia/colada";
import { useVirtualizer } from "@tanstack/vue-virtual";
import { BAlert, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, ref, useId } from "vue";
import { about, type ComponentNotice, keys, status } from "../../api/generated";
import KeyValueGrid, { type KeyValue } from "../../components/KeyValueGrid.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem } from "../feedback";
import { quotaCores } from "../quota";
import { useTexts } from "../session";
import { TOOL_TONE, type Tool } from "../tools";
import AboutComponent from "./AboutComponent.vue";

/** From this many components the list is virtual (STK-02); a row is about this high before it is measured. */
const VIRTUAL_FROM = 200;
const ROW = 64;
const KNOWN_ECOSYSTEMS = new Set(["aquarium", "tool", "native", "vendored", "python", "cargo", "npm", "debian"]);

const { t, format } = useTexts();
const id = useId();
const query = useQuery({ key: keys.about(), query: ({ signal }) => about({ signal }) });
const info = computed(() => query.data.value);
// The record of the start comes with the status; without it the page shows the rest.
const report = useQuery({ key: keys.status(), query: ({ signal }) => status({ signal }) });
const tools = computed(() => report.data.value?.tools ?? []);
const components = computed<ComponentNotice[]>(() => info.value?.components ?? []);
const noticeTexts = computed<Record<string, string>>(() => info.value?.notice_texts ?? {});
const search = ref("");
const ecosystem = ref<string | null>(null);

const ecosystemLabel = (value: string): string =>
  KNOWN_ECOSYSTEMS.has(value) ? t(`vue.about.ecosystem.${value}`) : value;

const ecosystemOptions = computed(() => {
  const seen = new Set(components.value.map((item) => item.ecosystem));
  return [
    { value: null, text: t("vue.about.components_all") },
    ...[...seen].map((value) => ({ value, text: ecosystemLabel(value) })),
  ];
});

const filteredComponents = computed<ComponentNotice[]>(() => {
  const term = search.value.trim().toLowerCase();
  const chosen = ecosystem.value;
  return components.value.filter((item) => {
    if (chosen !== null && item.ecosystem !== chosen) {
      return false;
    }
    if (!term) {
      return true;
    }
    return (
      item.name.toLowerCase().includes(term) ||
      item.license.toLowerCase().includes(term) ||
      item.ecosystem.toLowerCase().includes(term) ||
      item.inclusion.toLowerCase().includes(term)
    );
  });
});

const scroller = ref<HTMLElement | null>(null);
const virtual = computed(() => filteredComponents.value.length >= VIRTUAL_FROM);
const virtualizer = useVirtualizer(
  computed(() => ({
    count: filteredComponents.value.length,
    getScrollElement: () => scroller.value,
    estimateSize: () => ROW,
    overscan: 10,
  })),
);
const rows = computed(() => virtualizer.value.getVirtualItems());
const measure = (element: unknown): void => {
  if (element instanceof Element) {
    virtualizer.value.measureElement(element);
  }
};
const componentKey = (item: ComponentNotice): string => `${item.ecosystem}:${item.name}:${item.version}`;

/**
 * The banner's size: as large as the card's width lets the widest line fit, a character of Geist Mono being 0.6 of
 * its size wide, and no larger than 1.25rem on a wide screen.
 */
const size = computed(() => {
  const columns = Math.max(1, ...(info.value?.banner.split("\n").map((line) => line.length) ?? []));
  return `min(1.25rem, ${(100 / columns / 0.6).toFixed(3)}cqi)`;
});
// The variant of the family with its name, as "Aquarium Reef"; the template itself names none.
const family = computed(() => {
  const variant = info.value?.aquarium.variant ?? "";
  return `Aquarium ${variant.charAt(0).toUpperCase()}${variant.slice(1)}`.trimEnd();
});
const facts = computed<KeyValue[]>(() => {
  const found = info.value;
  if (found === undefined) {
    return [];
  }
  return [
    { key: "version", label: t("vue.about.version"), value: found.version },
    { key: "license", label: t("vue.about.license"), value: found.license || t("vue.about.no_license") },
    { key: "aquarium", label: family.value, value: found.aquarium.version },
    { key: "python", label: t("vue.about.python"), value: found.python },
    { key: "architecture", label: t("vue.about.architecture"), value: found.architecture },
    ...(found.repository ? [{ key: "repository", label: t("vue.about.repository"), value: found.repository }] : []),
  ];
});
// The system the program started on: what Docker gave the container, and what the image is built from.
const system = computed<KeyValue[]>(() => {
  const found = report.data.value?.system;
  if (!found) {
    return [];
  }
  const quota = quotaCores(found.cpu_quota);
  const cores =
    quota === null
      ? t("vue.about.cores_value", { cores: found.cores })
      : t("vue.about.cores_quota", { cores: found.cores, quota });
  return [
    { key: "django", label: t("vue.about.django"), value: found.django },
    { key: "granian", label: t("vue.about.granian"), value: found.granian },
    { key: "cores", label: t("vue.about.cores"), value: cores },
    ...(found.memory_limit
      ? [{ key: "memory", label: t("vue.about.memory"), value: `${format(Math.round(found.memory_limit / 1_000_000))} MB` }]
      : []),
    ...(found.base_image ? [{ key: "base_image", label: t("vue.about.base_image"), value: found.base_image }] : []),
  ];
});
// A tool's facts beside its name: where it is, the checksum of its file, and what this build can do.
const toolFacts = (tool: Tool): KeyValue[] => [
  { key: "path", label: t("vue.about.tool_path"), value: tool.path },
  ...(tool.sha256 ? [{ key: "sha256", label: t("vue.about.tool_checksum"), value: tool.sha256 }] : []),
  ...(tool.capabilities.length > 0
    ? [{ key: "capabilities", label: t("vue.about.tool_capabilities"), value: tool.capabilities.join(", ") }]
    : []),
];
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
        <a :href="info.aquarium.repository" rel="noopener">{{ family }}</a>
        {{ t("vue.about.template", { license: info.aquarium.license, copyright: info.aquarium.copyright }) }}
      </div>
    </section>
    <section v-if="system.length > 0" aria-labelledby="about-system-title" class="card">
      <div class="card-header">
        <h2 id="about-system-title" class="card-title">
          {{ t("vue.about.system") }}
        </h2>
      </div>
      <div class="card-body">
        <KeyValueGrid :items="system">
          <template #value="{ item }">
            <code v-if="item.key === 'base_image'">{{ item.value }}</code>
            <template v-else>
              {{ item.value }}
            </template>
          </template>
        </KeyValueGrid>
      </div>
    </section>
    <section v-if="tools.length > 0" aria-labelledby="about-tools-title" class="card">
      <div class="card-header">
        <h2 id="about-tools-title" class="card-title">
          {{ t("vue.about.tools") }}
        </h2>
      </div>
      <ul class="list-group list-group-flush">
        <li v-for="tool in tools" :key="tool.name" class="list-group-item">
          <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
            <strong>{{ tool.name }}</strong>
            <span v-if="tool.version">{{ tool.version }}</span>
            <StatusBadge
              :tone="TOOL_TONE[tool.state]"
              :label="t(`vue.status.tool_${tool.state}`)"
              dot
              class="ms-auto"
            />
          </div>
          <KeyValueGrid :items="toolFacts(tool)" horizontal>
            <template #value="{ item }">
              <code v-if="item.key !== 'capabilities'">{{ item.value }}</code>
              <template v-else>
                {{ item.value }}
              </template>
            </template>
          </KeyValueGrid>
        </li>
      </ul>
    </section>
    <section v-if="components.length > 0" aria-labelledby="about-components-title" class="card">
      <div class="card-header d-flex flex-wrap align-items-center gap-2">
        <h2 id="about-components-title" class="card-title mb-0">
          {{ t("vue.about.components") }}
        </h2>
        <span class="text-secondary small ms-auto">
          {{ t("vue.about.components_count", { shown: format(filteredComponents.length), total: format(components.length) }) }}
        </span>
      </div>
      <div class="card-body about-filter">
        <form class="row g-3 align-items-end" @submit.prevent>
          <BFormGroup
            :label="t('vue.about.components_search')"
            :label-for="`${id}-components-search`"
            class="col-sm-7 col-md-8"
          >
            <BFormInput
              :id="`${id}-components-search`"
              v-model="search"
              type="search"
              :placeholder="t('vue.about.components_search_placeholder')"
            />
          </BFormGroup>
          <BFormGroup
            :label="t('vue.about.components_ecosystem')"
            :label-for="`${id}-components-ecosystem`"
            class="col-sm-5 col-md-4"
          >
            <BFormSelect
              :id="`${id}-components-ecosystem`"
              v-model="ecosystem"
              :options="ecosystemOptions"
            />
          </BFormGroup>
        </form>
      </div>
      <div v-if="filteredComponents.length === 0" class="card-body text-secondary">
        {{ t("vue.about.components_none") }}
      </div>
      <div
        v-else-if="virtual"
        ref="scroller"
        class="about-components"
        tabindex="0"
        role="list"
        :aria-label="t('vue.about.components_list')"
      >
        <div class="about-components-body" :style="{ height: `${virtualizer.getTotalSize()}px` }">
          <div
            v-for="row in rows"
            :key="componentKey(filteredComponents[row.index] as ComponentNotice)"
            :ref="measure"
            :data-index="row.index"
            class="list-group-item about-components-row"
            role="listitem"
            :style="{ transform: `translateY(${row.start}px)` }"
          >
            <AboutComponent
              :item="filteredComponents[row.index] as ComponentNotice"
              :ecosystem="ecosystemLabel((filteredComponents[row.index] as ComponentNotice).ecosystem)"
              :texts="noticeTexts"
            />
          </div>
        </div>
      </div>
      <ul v-else class="list-group list-group-flush">
        <li v-for="item in filteredComponents" :key="componentKey(item)" class="list-group-item">
          <AboutComponent :item="item" :ecosystem="ecosystemLabel(item.ecosystem)" :texts="noticeTexts" />
        </li>
      </ul>
    </section>
  </div>
</template>
