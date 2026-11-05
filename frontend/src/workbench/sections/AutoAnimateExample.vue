<script setup lang="ts">
// AutoAnimate for lists (STK-02): an entry that comes or goes moves the others smoothly; still with reduced motion.
import { vAutoAnimate } from "@formkit/auto-animate/vue";
import { Plus, X } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import { ref } from "vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";

const { t, language } = useTexts();
const faker = demo(language.value, 71);
const items = ref(Array.from({ length: 3 }, () => ({ id: faker.string.uuid(), name: faker.commerce.productName() })));

function add(): void {
  items.value = [{ id: faker.string.uuid(), name: faker.commerce.productName() }, ...items.value];
}

function remove(id: string): void {
  items.value = items.value.filter((item) => item.id !== id);
}
</script>

<template>
  <div class="vstack gap-2">
    <div>
      <BButton variant="outline-secondary" size="sm" @click="add">
        <Plus class="icon" aria-hidden="true" />
        {{ t("vue.workbench.sample.add") }}
      </BButton>
    </div>
    <ul v-auto-animate class="list-group">
      <li v-for="item in items" :key="item.id" class="list-group-item d-flex align-items-center">
        <span class="flex-grow-1">{{ item.name }}</span>
        <BButton
          variant="link"
          size="sm"
          :aria-label="t('vue.workbench.sample.remove', { name: item.name })"
          @click="remove(item.id)"
        >
          <X class="icon" aria-hidden="true" />
        </BButton>
      </li>
    </ul>
  </div>
</template>
