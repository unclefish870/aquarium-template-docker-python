<script setup lang="ts">
// One shipped third-party component on the "About" page (LIC-01, LIC-05): name, version, ecosystem and license, how
// it is included in the user's language, its source, its notice and the license texts it ships with (a Rust crate or
// library compiled into a binary), which the page holds once for all components.
import type { ComponentNotice } from "../../api/generated";
import StatusBadge from "../../components/StatusBadge.vue";
import { useTexts } from "../session";

const props = defineProps<{ item: ComponentNotice; ecosystem: string; texts: Record<string, string> }>();

/** The kinds of inclusion the page has a text for; older reference data without one shows the English text. */
const KNOWN_KINDS = new Set([
  "template",
  "python_runtime",
  "extension",
  "vendored",
  "python",
  "python_wheel",
  "npm",
  "debian_base",
  "debian_runtime",
  "rust_crate",
  "native_library",
]);

const { t } = useTexts();
const inclusion = (): string =>
  KNOWN_KINDS.has(props.item.kind)
    ? t(`vue.about.inclusion.${props.item.kind}`, { within: props.item.part_of })
    : props.item.inclusion;
const isHttpUrl = (value: string): boolean => value.startsWith("https://") || value.startsWith("http://");
const ownTexts = (): string[] =>
  props.item.texts.map((key) => props.texts[key]).filter((text): text is string => Boolean(text));
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-2">
    <strong>{{ item.name }}</strong>
    <span v-if="item.version" class="text-secondary">{{ item.version }}</span>
    <StatusBadge tone="info" :label="ecosystem" />
    <code class="ms-auto">{{ item.license }}</code>
  </div>
  <div v-if="item.inclusion || item.source" class="small text-secondary mt-1 d-flex flex-wrap gap-3">
    <span v-if="item.inclusion">{{ inclusion() }}</span>
    <a
      v-if="isHttpUrl(item.source)"
      :href="item.source"
      rel="noopener"
      :aria-label="t('vue.about.components_source_of', { name: item.name })"
    >
      {{ t("vue.about.components_source") }}
    </a>
    <span v-else-if="item.source">{{ item.source }}</span>
  </div>
  <details v-if="item.notice" class="mt-2">
    <summary class="small text-secondary">
      {{ t("vue.about.components_notice") }}
    </summary>
    <pre class="about-notice small mt-2 mb-0">{{ item.notice }}</pre>
  </details>
  <details v-if="ownTexts().length > 0" class="mt-2">
    <summary class="small text-secondary">
      {{ t("vue.about.components_texts") }}
    </summary>
    <pre v-for="(text, index) in ownTexts()" :key="index" class="about-notice small mt-2 mb-0">{{ text }}</pre>
  </details>
</template>
