<script setup lang="ts">
// The workbench's section (UI-12). The QR code of the two-factor setup (block two-factor): drawn from the server's
// numbers as an SVG path, dark on light in either scheme, so that a phone reads it. Here a pattern that only looks like
// one.
import { computed } from "vue";
import QrCode from "./QrCode.vue";
import { useTexts } from "../app/session";
import { demo } from "../workbench/demo";

const SIDE = 25;
const { language } = useTexts();

function finder(x: number, y: number): string {
  return `M${x} ${y}h7v7h-7zM${x + 1} ${y + 1}v5h5v-5zM${x + 2} ${y + 2}h3v3h-3z`;
}

const path = computed(() => {
  const faker = demo(language.value, 101);
  const modules: string[] = [finder(0, 0), finder(SIDE - 7, 0), finder(0, SIDE - 7)];
  for (let y = 0; y < SIDE; y += 1) {
    for (let x = 0; x < SIDE; x += 1) {
      const corner = (x < 8 && y < 8) || (x > SIDE - 9 && y < 8) || (x < 8 && y > SIDE - 9);
      if (!corner && faker.datatype.boolean()) {
        modules.push(`M${x} ${y}h1v1h-1z`);
      }
    }
  }
  return modules.join("");
});
</script>

<template>
  <QrCode :side="SIDE" :path="path" />
</template>
