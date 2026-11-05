<script setup lang="ts">
// The workbench's section (UI-12). A list put in order with SortableList (block sortable): dragged by its handle, or
// picked up with Space, moved with the arrow keys and put down with Space; every step is announced.
import { ref } from "vue";
import { useTexts } from "../app/session";
import { demo } from "../workbench/demo";
import SortableList from "./SortableList.vue";

const { t, language } = useTexts();
const faker = demo(language.value, 53);
const tasks = ref(
  Array.from({ length: 5 }, (_, index) => ({
    id: index + 1,
    name: faker.commerce.productName(),
    owner: faker.person.fullName(),
  })),
);
</script>

<template>
  <SortableList
    v-model="tasks"
    :label="t('vue.workbench.sample.order')"
    :name="(task) => task.name"
    :item-key="(task) => task.id"
  >
    <template #default="{ item }">
      <div>{{ item.name }}</div>
      <div class="text-secondary small">
        {{ item.owner }}
      </div>
    </template>
  </SortableList>
</template>
