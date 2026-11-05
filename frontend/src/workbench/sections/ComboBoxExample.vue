<script setup lang="ts">
// A choice from a list that one can search (ComboBox, Fuse.js): one value, or several as tags. A short fixed list
// stays a plain select.
import { computed, ref, useId } from "vue";
import ComboBox, { type ComboOption } from "../../components/ComboBox.vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";

const { t, language } = useTexts();
const id = useId();
const options = computed<ComboOption[]>(() => {
  const faker = demo(language.value, 41);
  const cities = new Set(Array.from({ length: 20 }, () => faker.location.city()));
  return [...cities].map((city) => ({ value: city, text: city }));
});
const one = ref<string | undefined>(undefined);
const several = ref<string[]>([]);
</script>

<template>
  <div class="vstack gap-3">
    <div>
      <label class="form-label" :for="`${id}-one`">{{ t("vue.workbench.sample.city") }}</label>
      <ComboBox :id="`${id}-one`" v-model="one" :options="options" />
    </div>
    <div>
      <label class="form-label" :for="`${id}-several`">{{ t("vue.workbench.sample.cities") }}</label>
      <ComboBox
        :id="`${id}-several`"
        v-model="several"
        :options="options"
        multiple
      />
    </div>
  </div>
</template>
