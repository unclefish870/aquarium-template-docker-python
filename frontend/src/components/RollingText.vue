<script setup lang="ts">
// A text whose numbers roll to their new values with Number-Flow (STK-02), for figures that change while one watches,
// such as the counts of a running job: the words stay as `t()` writes them, each number placeholder becomes a figure
// in the language's form (still when the device asks for less motion). Screen readers read the sentence as written.
// The pieces are put together by a render function, so that no space of the template comes between them.
import NumberFlow from "@number-flow/vue";
import { computed, h } from "vue";
import { useTexts } from "../texts";
import type { Params } from "../texts";

const props = defineProps<{ text: string; params: Params }>();

const { parts, language } = useTexts();
const pieces = computed(() => parts(props.text, props.params));
const Sentence = () =>
  h(
    "span",
    { class: "rolling-text" },
    pieces.value.map((piece) =>
      "number" in piece ? h(NumberFlow, { value: piece.number, locales: language.value }) : piece.text,
    ),
  );
</script>

<template>
  <Sentence />
</template>
