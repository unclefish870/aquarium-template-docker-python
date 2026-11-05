<script setup lang="ts">
// Avatars (STK-02): initials on a colour of the palette, the same name always on the same colour; a stack shows a
// few and counts the rest. No pictures.
import { computed } from "vue";
import AvatarStack from "../../components/AvatarStack.vue";
import InitialsAvatar from "../../components/InitialsAvatar.vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";

const { language } = useTexts();
const names = computed(() => {
  const faker = demo(language.value, 11);
  return Array.from({ length: 9 }, () => faker.person.fullName());
});
const sizes = ["xs", "sm", "md", "lg"] as const;
</script>

<template>
  <div class="vstack gap-2">
    <p class="mb-0">
      <InitialsAvatar
        v-for="(size, index) in sizes"
        :key="size"
        class="me-2"
        :name="names[index] ?? ''"
        :size="size"
      />
    </p>
    <AvatarStack :names="names" />
  </div>
</template>
