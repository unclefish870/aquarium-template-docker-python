<script setup lang="ts">
// Date, time, colour and range (STK-02, STK-04 "native first"): the browser's own inputs, each with its label; no
// picker library. The colour starts on the accent token, as the page draws it.
import { BFormGroup, BFormInput } from "bootstrap-vue-next";
import { onMounted, ref, useId } from "vue";
import { useTexts } from "../../app/session";
import { REFERENCE } from "../demo";

const { t } = useTexts();
const id = useId();
const date = ref(REFERENCE.toISOString().slice(0, 10));
const time = ref("08:30");
const colour = ref("");
const share = ref("40");

onMounted(() => {
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--color-accent").trim();
  if (/^#[0-9a-f]{6}$/i.test(accent)) {
    colour.value = accent;
  }
});
</script>

<template>
  <div class="row g-3">
    <BFormGroup :label="t('vue.workbench.sample.date')" :label-for="`${id}-date`" class="col-sm-6 mb-0">
      <BFormInput :id="`${id}-date`" v-model="date" type="date" />
    </BFormGroup>
    <BFormGroup :label="t('vue.workbench.sample.time')" :label-for="`${id}-time`" class="col-sm-6 mb-0">
      <BFormInput :id="`${id}-time`" v-model="time" type="time" />
    </BFormGroup>
    <BFormGroup :label="t('vue.workbench.sample.colour')" :label-for="`${id}-colour`" class="col-sm-6 mb-0">
      <BFormInput :id="`${id}-colour`" v-model="colour" type="color" />
    </BFormGroup>
    <BFormGroup
      :label="t('vue.workbench.sample.share', { share })"
      :label-for="`${id}-share`"
      class="col-sm-6 mb-0"
    >
      <BFormInput
        :id="`${id}-share`"
        v-model="share"
        type="range"
        min="0"
        max="100"
        step="5"
      />
    </BFormGroup>
  </div>
</template>
