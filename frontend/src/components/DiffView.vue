<script setup lang="ts">
// Two versions of a text side by side or in one column, only for reading (STK-02): what a dry run would change, what
// an entry of the audit log changed. CodeMirror's merge view marks removed and added lines and the changed words in
// them, folds long unchanged stretches and highlights the language. In one column the old lines stand above the new
// ones; on a narrow screen the view always takes one column. For a short value, WordDiff is enough.
import { MergeView, unifiedMergeView } from "@codemirror/merge";
import { EditorState, type Extension } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { useMediaQuery } from "@vueuse/core";
import { computed, onBeforeUnmount, onMounted, useTemplateRef, watch } from "vue";
import { useTexts } from "../texts";
import { basics, type EditorLanguage, loadLanguage } from "./editor";

const props = withDefaults(
  defineProps<{
    before: string;
    after: string;
    language?: EditorLanguage;
    /** `split` shows both versions side by side where the screen is wide enough. */
    layout?: "split" | "unified";
  }>(),
  { language: "text", layout: "unified" },
);

const { t } = useTexts();
const host = useTemplateRef<HTMLDivElement>("host");
const wide = useMediaQuery("(min-width: 768px)");
const split = computed(() => props.layout === "split" && wide.value);
const collapse = { margin: 3, minSize: 4 };
let shown: { destroy(): void } | undefined;
// A newer drawing replaces one that still waits for its language.
let drawing = 0;

function reading(language: Extension, label: string): Extension {
  return [
    basics(t),
    language,
    EditorState.readOnly.of(true),
    EditorView.contentAttributes.of({ "aria-readonly": "true", "aria-label": label }),
  ];
}

async function draw(): Promise<void> {
  const turn = ++drawing;
  const language = await loadLanguage(props.language);
  if (turn !== drawing) {
    return;
  }
  shown?.destroy();
  shown = undefined;
  if (host.value === null) {
    return;
  }
  if (split.value) {
    shown = new MergeView({
      parent: host.value,
      a: { doc: props.before, extensions: reading(language, t("vue.diff.before")) },
      b: { doc: props.after, extensions: reading(language, t("vue.diff.after")) },
      collapseUnchanged: collapse,
      gutter: true,
    });
  } else {
    shown = new EditorView({
      parent: host.value,
      state: EditorState.create({
        doc: props.after,
        extensions: [
          reading(language, t("vue.diff.changes")),
          unifiedMergeView({
            original: props.before,
            mergeControls: false,
            gutter: true,
            collapseUnchanged: collapse,
          }),
        ],
      }),
    });
  }
}

onMounted(() => void draw());
onBeforeUnmount(() => {
  drawing++;
  shown?.destroy();
  shown = undefined;
});
watch(
  () => [props.before, props.after, props.language, split.value],
  () => void draw(),
  // After the page shows the change, so that the host exists when the versions stop being equal.
  { flush: "post" },
);
</script>

<template>
  <div class="diff-view">
    <p v-if="before === after" class="text-secondary mb-0">
      {{ t("vue.diff.same") }}
    </p>
    <div
      v-else
      ref="host"
      class="code-editor"
      :class="{ 'is-split': split }"
    />
  </div>
</template>
