<script setup lang="ts">
// The backups (BAK-01), for administrators: where they go, and a warning when that is the disk of /config (BAK-05);
// every backup with its version, its size and its last check, which the file cache keeps, so that the list never reads
// the archives (DAT-14); back up now, verify one, restore one. A restore shows first what it would
// replace and asks (UI-07); while it runs, the app shows the maintenance notice (BAK-04). One backup operation at a
// time: while one waits or runs, the buttons wait too, and the page says which. A backup from elsewhere, such as
// another computer, is uploaded here and then restored the same way; each backup downloads (module `transfer`).
// A backup with the program's external database replaces it too; the dialog offers to leave it as it is (BAK-02).
// After a restore, the page names what the modules' checks found on /data that does not match the restored data
// (BAK-08): the newest restore among the jobs that ended, until another one comes.
import { Archive } from "@lucide/vue";
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import {
  backup,
  CSRF_COOKIE,
  commands,
  dirBackup,
  exportBackup,
  job as jobStatus,
  keys,
  type RestoreReport,
  restore,
  verify,
} from "../../api/generated";
import EmptyState from "../../components/EmptyState.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import DownloadButton from "../../transfer/DownloadButton.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import UploadZone from "../../transfer/UploadZone.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../feedback";
import { useJobList } from "../jobs";
import { readAgain, usePolling } from "../polling";
import { useTexts } from "../session";
import { vScrollable } from "../../components/scrolling";

// The commands of this page; the newest of their jobs that waits or runs holds the buttons.
const OPERATIONS = ["backup", "verify", "restore"];

const { t, format } = useTexts();
const feedback = useFeedback();
const cache = useQueryCache();
const list = useQuery({ key: keys.dirBackup(), query: ({ signal }) => dirBackup({}, { signal }) });
usePolling(list);
const running = useJobList({ status: "running" });
const queued = useJobList({ status: "queued" });
const operation = computed(() =>
  [...(running.data.value?.jobs ?? []), ...(queued.data.value?.jobs ?? [])].find((job) =>
    OPERATIONS.includes(job.command),
  ),
);
// The newest ended jobs come first: the first restore among them is the last one.
const ended = useJobList({ status: "finished", limit: 20 });
const lastRestore = computed(() => ended.data.value?.jobs.find((job) => job.command === "restore")?.id);
const restored = useQuery({
  key: computed(() => keys.job({ job: lastRestore.value ?? 0 })),
  query: ({ signal }) => jobStatus({ job: lastRestore.value ?? 0 }, { signal }),
  enabled: computed(() => lastRestore.value !== undefined),
});
const differs = computed(() => {
  const result = restored.data.value?.result as Partial<RestoreReport> | null | undefined;
  return (result?.checks ?? []).filter((found) => found.error_id !== null || found.missing + found.changed + found.unrecorded > 0);
});
const sending = ref(false);
const busy = computed(() => sending.value || operation.value !== undefined);

const size = (bytes: number) => `${format(Math.round(bytes / 100_000) / 10)} MB`;

async function start(call: () => Promise<number | null>, message: string): Promise<void> {
  sending.value = true;
  try {
    const job = await call();
    if (job !== null) {
      feedback.notify(t(message, { job }));
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    sending.value = false;
    await readAgain(cache, ["api", "dir_job"], ["api", "dir_backup"]);
  }
}

const jobOf = (answer: object): number | null => ("job" in answer && typeof answer.job === "number" ? answer.job : null);

const backUp = () => start(async () => jobOf(await backup()), "vue.backups.started");

const check = (name: string) => start(async () => jobOf(await verify({ name })), "vue.backups.verifying");

function replaced(report: RestoreReport): string[] {
  return [
    t("vue.backups.restore_from", { name: report.name, version: report.version, time: format(new Date(report.created)) }),
    ...report.replaced.map((file) => t("vue.backups.replaces", { file })),
    ...(report.external_missing
      ? [t("vue.backups.external_missing")]
      : report.external_database
        ? [t("vue.backups.external", { database: report.external_database, count: report.external_tables.length })]
        : report.external
          ? [t("vue.backups.external_kept")]
          : []),
    t("vue.backups.safety"),
    ...(report.confirm_key
      ? [t("vue.backups.other_key", { fingerprint: report.signer })]
      : report.other_key
        ? [t("vue.backups.other_key_soft", { fingerprint: report.signer })]
        : []),
  ];
}

// A backup another key signed shows that key's fingerprint in the preview; the yes confirms it (BAK-03). One with
// the external database offers to restore only /config (`internal_only`); when no external database is set up here,
// the preview says that only /config comes back, and the yes restores just that.
const bringBack = (name: string) =>
  start(async () => {
    let signedBy: string | undefined;
    let external = false;
    let missing = false;
    const answer = await runConfirmed(
      commands.restore,
      {
        title: t("vue.backups.restore_title"),
        question: t("vue.backups.restore_question", { name }),
        action: t("vue.backups.restore_now"),
        danger: true,
        option: { label: t("vue.backups.internal_only"), offered: () => external && !missing },
      },
      ({ chosen, ...flags }) =>
        restore({
          name,
          ...flags,
          ...("confirm" in flags && signedBy ? { signed_by: signedBy } : {}),
          ...(chosen || ("confirm" in flags && missing) ? { internal_only: true } : {}),
        }),
      (preview) => {
        if (!("replaced" in preview)) {
          return [];
        }
        signedBy = preview.confirm_key ? preview.signer : undefined;
        external = preview.external;
        missing = preview.external_missing;
        return replaced(preview);
      },
    );
    return answer === null ? null : jobOf(answer);
  }, "vue.backups.restoring");

// An uploaded backup waits on /config under the name of its manifest; the restore takes it from there.
function uploaded(result: Record<string, string>): void {
  const name = result.backup;
  if (name !== undefined) {
    void bringBack(name);
  }
}
</script>

<template>
  <PageHeader :title="t('vue.backups.title')">
    <template #actions>
      <ExportButton :export="exportBackup" />
      <BButton variant="primary" :disabled="busy" @click="backUp">
        {{ t("vue.backups.create") }}
      </BButton>
    </template>
  </PageHeader>
  <BAlert v-if="operation" :model-value="true" variant="info">
    {{ t(`vue.backups.running.${operation.command}`) }}
    <RouterLink :to="{ name: 'job', params: { job: operation.id } }">
      {{ t("vue.jobs.title_of", { job: operation.id, what: operation.command }) }}
    </RouterLink>
  </BAlert>
  <BAlert
    v-for="found in differs"
    :key="found.check"
    :model-value="true"
    variant="warning"
  >
    <template v-if="found.error_id !== null">
      {{ t("backup.checked_failed", { check: found.check, error_id: found.error_id }) }}
    </template>
    <template v-else>
      {{
        t("backup.checked_differs", {
          check: found.check,
          missing: found.missing,
          changed: found.changed,
          unrecorded: found.unrecorded,
          count: found.checked,
        })
      }}
      <ul class="mb-0">
        <li v-for="path in found.examples" :key="path">
          <code>{{ path }}</code>
        </li>
      </ul>
      <template v-if="found.command">
        {{ t("backup.checked_command", { command: found.command }) }}
      </template>
    </template>
  </BAlert>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.backups.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[6, 8, 7]" />
  <template v-else-if="list.data.value">
    <BAlert v-if="list.data.value.same_device" :model-value="true" variant="warning">
      {{ t("vue.backups.same_device") }}
    </BAlert>
    <UploadZone
      class="mb-3"
      purpose="backup"
      :csrf-cookie="CSRF_COOKIE"
      :label="t('vue.backups.upload')"
      :hint="t('vue.backups.upload_hint')"
      accept=".gz,.enc"
      :disabled="busy"
      @done="uploaded"
    />
    <div class="card">
      <div class="card-body">
        <p class="mb-0">
          {{ t("vue.backups.folder") }} <code>{{ list.data.value.folder }}</code>
        </p>
      </div>
      <EmptyState v-if="list.data.value.backups.length === 0" :icon="Archive" :title="t('vue.backups.none')" />
      <div v-else v-scrollable class="table-responsive">
        <table class="table card-table table-vcenter">
          <thead>
            <tr>
              <th scope="col">
                {{ t("vue.backups.name") }}
              </th>
              <th scope="col">
                {{ t("vue.backups.created") }}
              </th>
              <th scope="col">
                {{ t("vue.backups.version") }}
              </th>
              <th scope="col">
                {{ t("vue.backups.size") }}
              </th>
              <th scope="col">
                {{ t("vue.backups.checked") }}
              </th>
              <th scope="col">
                <span class="visually-hidden">{{ t("vue.backups.actions") }}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in list.data.value.backups" :key="entry.name">
              <td>
                <div class="d-flex flex-wrap align-items-center gap-2">
                  <code>{{ entry.name }}</code>
                  <StatusBadge v-if="entry.encrypted" tone="secondary" :label="t('vue.backups.encrypted')" />
                </div>
              </td>
              <td>{{ format(new Date(entry.created)) }}</td>
              <td>{{ entry.version }}</td>
              <td>{{ size(entry.size) }}</td>
              <td>
                <div v-if="entry.checked" class="d-flex flex-wrap align-items-center gap-2">
                  <StatusBadge
                    :tone="entry.checked.sound ? 'success' : 'danger'"
                    :label="t(entry.checked.sound ? 'vue.backups.sound' : 'vue.backups.damaged')"
                  />
                  <StatusBadge v-if="entry.checked.other_key" tone="warning" :label="t('vue.backups.other_key_badge')" />
                  <span class="text-secondary">{{ format(new Date(entry.checked.at)) }}</span>
                </div>
                <span v-else class="text-secondary">{{ t("vue.backups.unchecked") }}</span>
              </td>
              <td>
                <div class="btn-list flex-nowrap justify-content-end">
                  <DownloadButton
                    purpose="backup"
                    :file-key="entry.name"
                    :label="t('vue.backups.download')"
                    small
                  />
                  <BButton
                    size="sm"
                    variant="outline-primary"
                    :disabled="busy"
                    @click="check(entry.name)"
                  >
                    {{ t("vue.backups.verify") }}
                  </BButton>
                  <BButton
                    size="sm"
                    variant="outline-danger"
                    :disabled="busy"
                    @click="bringBack(entry.name)"
                  >
                    {{ t("vue.backups.restore") }}
                  </BButton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </template>
</template>
