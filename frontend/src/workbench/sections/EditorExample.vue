<script setup lang="ts">
// Code and longer text in CodeEditor (CodeMirror 6): the language loaded on use, the server's problems marked in the
// text, read-only where a value is only shown, one line as a form's field.
// The editor loads on use, as everywhere in the app; a static import would pull CodeMirror into the workbench.
import { defineAsyncComponent, ref, useId } from "vue";
import { useTexts } from "../../app/session";

const CodeEditor = defineAsyncComponent(() => import("../../components/CodeEditor.vue"));
const { t } = useTexts();
const id = useId();
const yaml = ref("jobs:\n  keep_days: 30\n  parallel: four\n");
const command = ref("dir job --state failed");
const problems = [{ from: 33, to: 37, message: "parallel: a whole number" }];
</script>

<template>
  <div class="vstack gap-3">
    <div>
      <p :id="`${id}-yaml`" class="form-label mb-1">
        {{ t("vue.workbench.sample.yaml") }}
      </p>
      <CodeEditor
        v-model="yaml"
        language="yaml"
        :labelledby="`${id}-yaml`"
        :problems="problems"
        :state="false"
      />
    </div>
    <div>
      <p :id="`${id}-line`" class="form-label mb-1">
        {{ t("vue.workbench.sample.command") }}
      </p>
      <CodeEditor v-model="command" :labelledby="`${id}-line`" single-line />
    </div>
  </div>
</template>
