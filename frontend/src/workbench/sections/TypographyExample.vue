<script setup lang="ts">
// The two fonts of the interface (UI-11, PLN-16): the tokens `font` for text and headings and `font-mono` for code,
// commands and figures that line up; self-hosted, only the character sets the program's languages need. The names
// come from the tokens as the page has them, so another font shows here without a change to this example.
import { onMounted, ref } from "vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const font = ref("");
const mono = ref("");

/** The first family of a font token, without its quotes. */
function family(token: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(token);
  return (value.split(",")[0] ?? "").trim().replace(/^["']|["']$/g, "");
}

onMounted(() => {
  font.value = family("--font");
  mono.value = family("--font-mono");
});
</script>

<template>
  <div class="vstack gap-2">
    <p class="h1 mb-0">
      {{ t("vue.workbench.sample.heading") }}
    </p>
    <p class="h3 mb-0">
      {{ t("vue.workbench.sample.subheading") }}
    </p>
    <p class="mb-0">
      {{ t("vue.workbench.sample.text") }} <span class="text-secondary">{{ t("vue.workbench.sample.hint") }}</span>
      <a href="#typography">{{ t("vue.workbench.sample.link") }}</a>
    </p>
    <pre class="command mb-0"><code>docker exec -it &lt;container&gt; program status</code></pre>
    <p class="text-secondary mb-0">
      {{ t("vue.workbench.sample.fonts", { font, mono }) }}
    </p>
  </div>
</template>
