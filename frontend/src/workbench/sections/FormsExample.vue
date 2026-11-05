<script setup lang="ts">
// Fields (UI-06, UI-14): every field with a visible label, a hint linked to it, and its error in words below it.
import { BFormCheckbox, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { ref, useId } from "vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const id = useId();
const text = ref("");
const wrong = ref("x");
const choice = ref("one");
const checked = ref(true);
</script>

<template>
  <div class="vstack gap-3">
    <BFormGroup
      :label="t('vue.workbench.sample.field')"
      :label-for="`${id}-text`"
      :description="t('vue.workbench.sample.hint')"
      class="mb-0"
    >
      <BFormInput :id="`${id}-text`" v-model="text" />
    </BFormGroup>
    <BFormGroup
      :label="t('vue.workbench.sample.wrong')"
      :label-for="`${id}-wrong`"
      :invalid-feedback="t('vue.workbench.sample.error')"
      :state="false"
      class="mb-0"
    >
      <BFormInput :id="`${id}-wrong`" v-model="wrong" :state="false" />
    </BFormGroup>
    <BFormGroup :label="t('vue.workbench.sample.choice')" :label-for="`${id}-choice`" class="mb-0">
      <BFormSelect
        :id="`${id}-choice`"
        v-model="choice"
        :options="[
          { value: 'one', text: t('vue.workbench.sample.option', { number: 1 }) },
          { value: 'two', text: t('vue.workbench.sample.option', { number: 2 }) },
        ]"
      />
    </BFormGroup>
    <BFormCheckbox :id="`${id}-check`" v-model="checked">
      {{ t("vue.workbench.sample.check") }}
    </BFormCheckbox>
  </div>
</template>
