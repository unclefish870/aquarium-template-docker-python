<script setup lang="ts">
// The workbench's section (UI-12). List and detail side by side in PaneSplit (block panes): the splitter dragged with
// the pointer or moved with the arrow keys, named after both panes; the sizes stay in this browser. A narrow screen
// stacks the panes.
import { computed, ref } from "vue";
import KeyValueGrid from "../components/KeyValueGrid.vue";
import { useTexts } from "../app/session";
import { demo } from "../workbench/demo";
import PaneSplit from "./PaneSplit.vue";

const { t, language } = useTexts();
const people = computed(() => {
  const faker = demo(language.value, 67);
  return Array.from({ length: 8 }, (_, index) => ({
    id: index + 1,
    name: faker.person.fullName(),
    city: faker.location.city(),
    job: faker.person.jobTitle(),
  }));
});
const chosen = ref(1);
const person = computed(() => people.value.find((one) => one.id === chosen.value));
const panes = computed(() => [
  { id: "list", label: t("vue.workbench.sample.names"), size: 35, min: 20, max: 70 },
  { id: "detail", label: t("vue.workbench.sample.detail"), min: 30 },
]);
</script>

<template>
  <PaneSplit name="workbench" :panes="panes">
    <template #list>
      <div class="list-group list-group-flush">
        <button
          v-for="one in people"
          :key="one.id"
          type="button"
          class="list-group-item list-group-item-action"
          :class="{ active: one.id === chosen }"
          :aria-current="one.id === chosen"
          @click="chosen = one.id"
        >
          {{ one.name }}
        </button>
      </div>
    </template>
    <template #detail>
      <div v-if="person" class="p-3">
        <KeyValueGrid
          :items="[
            { key: 'name', label: t('vue.workbench.sample.name'), value: person.name },
            { key: 'city', label: t('vue.workbench.sample.city'), value: person.city },
            { key: 'job', label: t('vue.workbench.sample.role'), value: person.job },
          ]"
        />
      </div>
    </template>
  </PaneSplit>
</template>
