<script setup lang="ts">
// Facts as label and value (STK-02), in a grid or one beside the other.
import { computed } from "vue";
import KeyValueGrid, { type KeyValue } from "../../components/KeyValueGrid.vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";

const { t, language, format } = useTexts();
const items = computed<KeyValue[]>(() => {
  const faker = demo(language.value, 31);
  return [
    { key: "name", label: t("vue.workbench.sample.name"), value: faker.person.fullName() },
    { key: "city", label: t("vue.workbench.sample.city"), value: faker.location.city() },
    { key: "since", label: t("vue.workbench.sample.since"), value: format(faker.date.past()) },
    { key: "jobs", label: t("vue.workbench.sample.jobs"), value: faker.number.int({ min: 10, max: 5000 }) },
  ];
});
</script>

<template>
  <div class="vstack gap-3">
    <KeyValueGrid :items="items" />
    <KeyValueGrid :items="items.slice(0, 2)" horizontal />
  </div>
</template>
