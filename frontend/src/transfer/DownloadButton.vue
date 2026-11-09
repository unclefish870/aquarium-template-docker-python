<script setup lang="ts">
// Download of one file (module `transfer`, STK-02): a normal link that looks like a button. The browser saves the
// file itself, never holds it in memory, and continues a broken download with `Range`; the server's purpose decides
// what the key names and who may have it. Every download of a program goes through this component.
import { Download } from "@lucide/vue";
import { computed } from "vue";
import { downloadAddress } from "./upload";

const props = defineProps<{
  /** The purpose on the server, such as `backup`. */
  purpose: string;
  /** What the purpose names the file by, such as the backup's name. */
  fileKey: string;
  /** What the button says. */
  label: string;
  /** The size, shown after the label, such as `2.5 MB`. */
  size?: string;
  /** A smaller button, for a row of a table. */
  small?: boolean;
}>();

const address = computed(() => downloadAddress(props.purpose, props.fileKey));
</script>

<template>
  <a
    class="download-button btn btn-outline-secondary"
    :class="{ 'btn-sm': small }"
    :href="address"
    download
  >
    <Download class="icon" aria-hidden="true" />
    {{ label }}<span v-if="size" class="text-secondary ms-1">({{ size }})</span>
  </a>
</template>
