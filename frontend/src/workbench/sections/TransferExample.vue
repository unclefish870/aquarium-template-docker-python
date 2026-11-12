<script setup lang="ts">
// Upload and download (module `transfer`): the zone uploads to the purpose `backup`, as the backups page does, so
// that another file shows the server's refusal; the button downloads the newest backup, and the export button writes
// the list of backups as CSV and downloads it once. A program registers its own purposes on the server and uses the
// same components on its pages; every table gets the export of its list.
import { useQuery } from "@pinia/colada";
import { ref } from "vue";
import { CSRF_COOKIE, dirBackup, exportBackup, keys } from "../../api/generated";
import { useTexts } from "../../app/session";
import DownloadButton from "../../transfer/DownloadButton.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import UploadZone from "../../transfer/UploadZone.vue";

const { t, format } = useTexts();
const list = useQuery({ key: keys.dirBackup(), query: ({ signal }) => dirBackup({}, { signal }) });
const answer = ref<string | null>(null);
const size = (bytes: number) => `${format(Math.round(bytes / 100_000) / 10)} MB`;
</script>

<template>
  <div class="vstack gap-3">
    <UploadZone
      purpose="backup"
      :csrf-cookie="CSRF_COOKIE"
      :label="t('vue.backups.upload')"
      :hint="t('vue.backups.upload_hint')"
      accept=".gz,.enc"
      @done="(result) => (answer = result.backup ?? null)"
    />
    <p v-if="answer" class="mb-0" role="status">
      {{ t("vue.workbench.sample.uploaded", { name: answer }) }}
    </p>
    <div class="btn-list">
      <ExportButton :export="exportBackup" />
      <DownloadButton
        v-if="list.data.value?.backups[0]"
        purpose="backup"
        :file-key="list.data.value.backups[0].name"
        :label="t('vue.backups.download')"
        :size="size(list.data.value.backups[0].size)"
      />
      <span v-else class="text-secondary">{{ t("vue.backups.none") }}</span>
    </div>
  </div>
</template>
