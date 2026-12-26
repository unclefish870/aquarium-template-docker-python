<script setup lang="ts">
// The status page (UI-13), the first view: is the program working, and what went wrong? The server's measurement as
// tiles (cores, workers, memory, the emergency mode), the volumes, the jobs that run (with what each uses now), wait
// (those that ask for an approval with their question) or were interrupted, the external programs as the last start found them (DAT-07), the last backup and where it
// went, the charts of the last day, and for administrators the recent events. Every part is polled. With access from
// outside it warns when the browser reached the program without HTTPS, and for administrators always when a reverse
// proxy with HTTPS in front is not trusted (SEC-07).
import { Archive, ListChecks } from "@lucide/vue";
import { useQuery } from "@pinia/colada";
import { BAlert, BButton, BProgress } from "bootstrap-vue-next";
import { computed, defineAsyncComponent } from "vue";
import { dirBackup, keys, status } from "../../api/generated";
import type { StatusReport } from "../../api/generated";
import EmptyState from "../../components/EmptyState.vue";
import EventSummary from "../../components/EventSummary.vue";
import KeyValueGrid from "../../components/KeyValueGrid.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import RollingText from "../../components/RollingText.vue";
import StatCard from "../../components/StatCard.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import TileCard from "../../components/TileCard.vue";
import type { Tone } from "../../components/tone";
import PageHeader from "../frame/PageHeader.vue";
import JobApproval from "../JobApproval.vue";
import { problem } from "../feedback";
import { BADGE, load, progress, continuable, shownState, useJobList, what } from "../jobs";
import { usePolling } from "../polling";
import { proxyNotTrusted } from "../proxy";
import { quotaCores } from "../quota";
import { sessionQuery, useTexts } from "../session";
import { TOOL_TONE } from "../tools";
import { useJobActions } from "../job-actions";
import HttpsWarning from "../../outside/HttpsWarning.vue"; // aquarium:block external-access

const StatusCharts = defineAsyncComponent(() => import("../../charts/StatusCharts.vue"));

const { t, format } = useTexts();

/** The CPU quota under the cores, in cores; none without a quota. */
function quotaHint(quota: string | null): string | undefined {
  const cores = quotaCores(quota);
  return cores === null ? undefined : t("vue.status.quota", { cores });
}
const session = useQuery(sessionQuery);
const account = computed(() => session.data.value?.account);
const admin = computed(() => account.value?.admin === true);
// A reverse proxy with HTTPS that the program does not trust; an administrator can change that (SEC-07).
const untrustedProxy = computed(() => admin.value && proxyNotTrusted(window.location, session.data.value?.https));

const report = useQuery({ key: keys.status(), query: ({ signal }) => status({ signal }) });
usePolling(report);
const running = useJobList({ status: "running" });
const queued = useJobList({ status: "queued", reverse: true });
const interrupted = useJobList({ status: "interrupted" });
const waiting = useJobList({ status: "waiting" });
const active = computed(() => [
  ...(running.data.value?.jobs ?? []),
  ...(queued.data.value?.jobs ?? []),
]);
const backups = useQuery({
  key: keys.dirBackup({ limit: 1 }),
  query: ({ signal }) => dirBackup({ limit: 1 }, { signal }),
  enabled: admin,
});
const newest = computed(() => backups.data.value?.backups[0]);
const actions = useJobActions();

const server = computed(() => report.data.value?.server);
const size = (bytes: number) => format(Math.round(bytes / 1_000_000)) + " MB";
const MEGABYTES = { style: "unit", unit: "megabyte", maximumFractionDigits: 0 } as const;

const emergency = computed<{ tone: Tone; label: string } | null>(() => {
  const stage = server.value?.stage;
  if (stage === undefined) {
    return null;
  }
  if (stage === null) {
    return { tone: "secondary", label: t("vue.status.emergency_unknown") };
  }
  return stage === 0
    ? { tone: "success", label: t("vue.status.emergency_off") }
    : { tone: "warning", label: t("vue.status.emergency_stage", { stage }) };
});

// What the external database can do, known without connecting.
type Database = StatusReport["connections"][number]["capabilities"];
const DATABASE_CAN = ["transactional_ddl", "migration_lock", "backup", "alter_in_place"] as const;
const databaseText = (database: Database) =>
  database === null
    ? null
    : t("status.database.can", {
        dialect: database.dialect,
        can: DATABASE_CAN.filter((key) => database[key])
          .map((key) => t(`status.database.${key}`))
          .join(", "),
      });

// How the file gateway reaches an area and what it can do there; `/config` is no area.
type Files = StatusReport["volumes"][number]["files"];
const CAN = [
  "folders",
  "atomic_rename",
  "server_side_copy",
  "range_reads",
  "free_space",
  "set_times",
] as const;
const filesText = (files: Files | null) =>
  files === null
    ? ""
    : ` · ${t("status.files.can", {
        reach: t(`status.files.${files.reach}`),
        can: CAN.filter((key) => files[key])
          .map((key) => t(`status.files.${key}`))
          .join(", "),
      })}`;

// How much is free: a folder that is missing has no free space to show.
type Volume = StatusReport["volumes"][number];
const freeText = (volume: Volume) => {
  // A remote storage: its server may not answer now, or may not tell its free space.
  if (volume.files?.reach === "remote") {
    if (volume.free_bytes === null) {
      return t("vue.status.unreachable");
    }
    if (!volume.files.free_space) {
      return t("vue.status.free_unknown");
    }
  }
  return volume.free_bytes === null ? t("vue.status.missing") : t("vue.status.free", { free: size(volume.free_bytes) });
};

// The volumes by name; the grid's slot writes the path, which the grid's titles would put in capitals, above the rest.
const volumes = computed(() =>
  (report.data.value?.volumes ?? []).map((volume) => ({
    key: volume.path,
    label: volume.name,
    value: `${freeText(volume)}, ${
      volume.writable ? t("vue.status.writable") : t("vue.status.not_writable")
    }${filesText(volume.files)}`,
  })),
);

// The connections to services outside the program, such as its external database: where, whether it answers, and
// for a database the program migrates whether its tables belong to this version.
const connections = computed(() =>
  (report.data.value?.connections ?? []).map((connection) => {
    const answered = connection.reachable === true && connection.seconds !== null;
    const state = connection.restore_interrupted ? "interrupted" : connection.migrations;
    const behind = state !== null && state !== "current";
    const checking = connection.configured && connection.reachable === null;
    const tone: Tone =
      !connection.configured || checking ? "secondary" : !answered ? "danger" : behind ? "warning" : "success";
    const label =
      connection.need !== null && connection.need !== connection.name
        ? `${connection.name} (${t(`status.connection_name.${connection.need}`)})`
        : t(`status.connection_name.${connection.name}`);
    return {
      key: connection.name,
      label,
      value: !connection.configured
        ? t("vue.status.connection_none")
        : checking
          ? t("vue.status.connection_checking")
          : !answered
          ? t("vue.status.connection_unreachable")
          : behind
            ? t(`vue.status.migrations_${state}`)
            : t("vue.status.connection_reachable", { ms: format(Math.round((connection.seconds ?? 0) * 1000)) }),
      target: connection.target,
      can: databaseText(connection.capabilities),
      tone,
    };
  }),
);
const connection = (key: string) => connections.value.find((item) => item.key === key);

// The external programs: a job that needs one starts only while the tool is ready.
const tools = computed(() => report.data.value?.tools ?? []);

// How the program runs (CTR-15, CTR-16, DAT-18): the caps and their source, the regulators, the stewards, the shared
// memory and cache, the variant's own services and the watcher; a value nobody measured yet stays out, never a placeholder.
const operation = computed(() => {
  const found = server.value;
  if (found === undefined) {
    return [];
  }
  const items: { key: string; label: string; value: string }[] = [];
  const add = (key: string, value: string | null) => {
    if (value !== null) {
      items.push({ key, label: t(`vue.status.${key}`), value });
    }
  };
  const or = <T,>(value: T | null, text: (value: T) => string) => (value === null ? null : text(value));
  add(
    "op_workers",
    or(found.workers_most, (most) =>
      t("vue.status.op_workers_value", {
        most,
        // aquarium:begin part worker-limit
        source: t(`status.workers_source.${found.workers_ceiling === null ? "cores" : "environment"}`),
        // aquarium:end part worker-limit
        // aquarium:without worker-limit source: t("status.workers_source.cores"),
      }),
    ),
  );
  add(
    "op_regulator",
    or(found.regulator, (state) =>
      found.draining > 0
        ? t("vue.status.op_draining", { state: t(`status.regulator_state.${state}`), draining: found.draining })
        : t(`status.regulator_state.${state}`),
    ),
  );
  add(
    "op_regulator_last",
    found.regulator === null || found.regulator_change === null || found.regulator_why === null
      ? null
      : t("vue.status.op_regulator_last_value", {
          change: t(`status.regulator_change.${found.regulator_change}`),
          why: t(`status.regulator_why.${found.regulator_why}`),
        }),
  );
  add(
    "op_jobs",
    or(found.jobs_most, (most) =>
      t("vue.status.op_jobs_value", {
        most,
        source: t(`status.jobs_source.${found.jobs_ceiling === null ? "program" : "environment"}`),
      }),
    ),
  );
  add("op_web_steward", or(found.steward_requests, (requests) => t("vue.status.op_steward_value", { requests })));
  add("op_mcp_steward", or(found.mcp_steward_requests, (requests) => t("vue.status.op_steward_value", { requests })));
  const budget = found.caches_budget;
  add(
    "op_caches",
    budget === null ? null : or(found.caches_used, (used) => t("vue.status.op_caches_value", { used: size(used), budget: size(budget) })),
  );
  // aquarium:begin part rack-cache
  add(
    "op_rack_cache",
    or(found.cache_rack, (used) =>
      [
        size(used),
        or(found.cache_entries, (entries) => t("vue.status.op_rack_cache_entries", { entries })),
        or(found.rack_most, (most) => t("vue.status.op_rack_cache_most", { most: size(most) })),
      ]
        .filter((part) => part !== null)
        .join(", "),
    ),
  );
  // aquarium:end part rack-cache
  const shm = found.shm_size;
  add(
    "op_shm",
    shm === null ? null : or(found.shm_used, (used) => t("vue.status.op_shm_value", { used: size(used), size: size(shm) })),
  );
  // aquarium:begin variant reef
  add(
    "op_scribe",
    or(found.scribe_queue, (queue) =>
      t("vue.status.op_scribe_value", { queue, failed: found.scribe_failed ?? 0 }),
    ),
  );
  // aquarium:end variant reef
  add(
    "op_watcher",
    or(found.watched, (watched) =>
      t("vue.status.op_watcher_value", { watched, crashes: found.crashes ?? 0, freezes: found.freezes ?? 0 }),
    ),
  );
  return items;
});
</script>

<template>
  <PageHeader
    :title="t('vue.status.title')"
    :pretitle="session.data.value ? t('web.status.version', { version: session.data.value.program.version }) : undefined"
  />
  <BAlert v-if="report.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.status.failed") }} {{ problem(report.error.value, t) }}
  </BAlert>

  <section aria-labelledby="system-title" class="mb-4" :aria-busy="report.isPending.value">
    <h2 id="system-title" class="visually-hidden">
      {{ t("vue.status.system") }}
    </h2>
    <SkeletonLines v-if="report.isPending.value" :widths="[5, 6, 4]" />
    <div v-else-if="server" class="row row-deck row-cards">
      <div class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('vue.status.cores')"
          :value="server.cores"
          :hint="quotaHint(server.quota)"
        />
      </div>
      <div class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('vue.status.web')"
          :value="server.running ? (server.workers ?? 0) : 0"
          :status="server.running ? undefined : 'danger'"
          :hint="
            !server.running
              ? t('vue.status.web_stopped', { by_cores: server.workers_by_cores })
              : server.threads === null
                ? t('vue.status.workers_uncounted', {
                  workers: server.workers ?? 0,
                  by_cores: server.workers_by_cores,
                  limit: server.threads_limit,
                })
                : t('vue.status.workers', {
                  workers: server.workers ?? 0,
                  by_cores: server.workers_by_cores,
                  limit: server.threads_limit,
                  threads: server.threads,
                })
          "
        />
      </div>
      <div v-if="server.memory_used !== null && server.memory_limit" class="col-sm-6 col-xl-3">
        <StatCard
          :label="t('vue.status.memory')"
          :value="Math.round(server.memory_used / 1_000_000)"
          :format="MEGABYTES"
          :hint="[
            t('vue.status.memory_used', {
              used: size(server.memory_used),
              limit: size(server.memory_limit),
            }),
            t('vue.status.memory_pressure', { pressure: format(server.memory_pressure ?? 0) }),
          ]"
        />
      </div>
      <div v-if="emergency" class="col-sm-6 col-xl-3">
        <TileCard :status="emergency.tone === 'warning' ? 'warning' : undefined">
          <div class="subheader">
            {{ t("vue.status.emergency") }}
          </div>
          <div class="mt-3">
            <StatusBadge :tone="emergency.tone" :label="emergency.label" dot />
          </div>
        </TileCard>
      </div>
    </div>
  </section>

  <!-- aquarium:begin block external-access -->
  <HttpsWarning />
  <!-- aquarium:end block external-access -->
  <BAlert v-if="untrustedProxy" :model-value="true" variant="warning">
    {{ t("vue.status.proxy_not_trusted") }}
  </BAlert>
  <BAlert v-if="report.data.value?.waiting_backups" :model-value="true" variant="warning">
    {{ t("vue.status.backups_waiting", { count: report.data.value.waiting_backups }) }}
  </BAlert>
  <BAlert
    v-for="due in report.data.value?.cleanups_due ?? []"
    :key="due.user ?? due.cleanups.join()"
    :model-value="true"
    variant="warning"
  >
    {{
      due.user === null
        ? t("vue.status.cleanup_due_anonymous", { cleanups: due.cleanups.join(", ") })
        : t("vue.status.cleanup_due", { user: due.user, cleanups: due.cleanups.join(", ") })
    }}
  </BAlert>

  <div class="overview mb-4">
    <section aria-labelledby="jobs-title" class="overview-jobs d-flex flex-column">
      <div class="card flex-grow-1">
        <div class="card-header">
          <h2 id="jobs-title" class="card-title">
            {{ t("vue.status.jobs") }}
          </h2>
          <div class="card-actions">
            <RouterLink :to="{ name: 'jobs' }">
              {{ t("vue.status.all_jobs") }}
            </RouterLink>
          </div>
        </div>
        <div v-if="running.isPending.value" class="card-body">
          <SkeletonLines :widths="[6, 4]" />
        </div>
        <EmptyState v-else-if="active.length === 0" :icon="ListChecks" :title="t('vue.status.no_jobs')" />
        <ul v-else class="list-group list-group-flush">
          <li v-for="job in active" :key="job.id" class="list-group-item">
            <div class="d-flex flex-wrap align-items-center gap-2">
              <RouterLink :to="{ name: 'job', params: { job: job.id } }">
                {{ t("vue.jobs.title_of", { job: job.id, what: what(job) }) }}
              </RouterLink>
              <StatusBadge
                :tone="BADGE[shownState(job)]"
                :label="t(`jobs.state.${shownState(job)}`)"
                dot
                :pulse="job.state === 'running'"
                class="ms-auto"
              />
            </div>
            <BProgress
              v-if="progress(job)"
              :value="progress(job)?.handled"
              :max="progress(job)?.total"
              class="progress-sm mt-2"
              :aria-label="t('vue.jobs.progress', { handled: progress(job)?.handled ?? 0, total: progress(job)?.total ?? 0 })"
            />
            <RollingText
              v-if="load(job)"
              class="d-block small text-secondary mt-1"
              :text="load(job)?.text ?? ''"
              :params="load(job)?.params ?? {}"
            />
          </li>
        </ul>
        <div v-if="(waiting.data.value?.jobs.length ?? 0) > 0" class="card-body">
          <h3 class="h4">
            {{ t("vue.status.waiting") }}
          </h3>
          <ul class="list-unstyled mb-0">
            <li v-for="job in waiting.data.value?.jobs" :key="job.id" class="mb-3">
              <RouterLink :to="{ name: 'job', params: { job: job.id } }">
                {{ t("vue.jobs.title_of", { job: job.id, what: what(job) }) }}
              </RouterLink>
              <JobApproval :job="job" :account="account" />
            </li>
          </ul>
        </div>
        <div v-if="(interrupted.data.value?.jobs.length ?? 0) > 0" class="card-body">
          <h3 class="h4">
            {{ t("vue.status.interrupted") }}
          </h3>
          <p class="text-secondary">
            {{ t("vue.status.interrupted_hint") }}
          </p>
          <ul class="list-unstyled mb-0 vstack gap-2">
            <li v-for="job in interrupted.data.value?.jobs" :key="job.id" class="d-flex flex-wrap align-items-center gap-2">
              <RouterLink :to="{ name: 'job', params: { job: job.id } }">
                {{ t("vue.jobs.title_of", { job: job.id, what: what(job) }) }}
              </RouterLink>
              <BButton
                v-if="account && continuable(job, account)"
                size="sm"
                variant="outline-primary"
                class="ms-auto"
                :disabled="actions.busy.value"
                @click="actions.cont(job.id)"
              >
                {{ t("vue.jobs.cont") }}
              </BButton>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <section v-if="volumes.length > 0" aria-labelledby="volumes-title" class="card overview-volumes">
      <div class="card-header">
        <h2 id="volumes-title" class="card-title">
          {{ t("vue.status.volumes") }}
        </h2>
      </div>
      <div class="card-body">
        <KeyValueGrid :items="volumes">
          <template #value="{ item }">
            <code class="d-block">{{ item.key }}</code>
            {{ item.value }}
          </template>
        </KeyValueGrid>
      </div>
    </section>

    <div class="overview-side vstack gap-3">
      <section v-if="operation.length > 0" aria-labelledby="operation-title" class="card">
        <div class="card-header">
          <h2 id="operation-title" class="card-title">
            {{ t("vue.status.operation") }}
          </h2>
        </div>
        <div class="card-body">
          <KeyValueGrid :items="operation" />
        </div>
      </section>

      <section v-if="connections.length > 0" aria-labelledby="connections-title" class="card">
        <div class="card-header">
          <h2 id="connections-title" class="card-title">
            {{ t("vue.status.connections") }}
          </h2>
        </div>
        <div class="card-body">
          <KeyValueGrid :items="connections">
            <template #value="{ item }">
              <code v-if="connection(item.key)?.target" class="d-block">{{ connection(item.key)?.target }}</code>
              <StatusBadge :tone="connection(item.key)?.tone ?? 'secondary'" :label="String(item.value)" dot />
              <span v-if="connection(item.key)?.can" class="d-block text-secondary small">{{ connection(item.key)?.can }}</span>
            </template>
          </KeyValueGrid>
        </div>
      </section>

      <section v-if="tools.length > 0" aria-labelledby="tools-title" class="card">
        <div class="card-header">
          <h2 id="tools-title" class="card-title">
            {{ t("vue.status.tools") }}
          </h2>
        </div>
        <ul class="list-group list-group-flush">
          <li v-for="tool in tools" :key="tool.name" class="list-group-item d-flex flex-wrap align-items-center gap-2">
            <span>{{ tool.name }}</span>
            <span v-if="tool.version" class="text-secondary">{{ tool.version }}</span>
            <StatusBadge
              :tone="TOOL_TONE[tool.state]"
              :label="t(`vue.status.tool_${tool.state}`)"
              dot
              class="ms-auto"
            />
          </li>
        </ul>
      </section>

      <section v-if="admin" aria-labelledby="backup-title" class="card">
        <div class="card-header">
          <h2 id="backup-title" class="card-title">
            {{ t("vue.status.backup") }}
          </h2>
          <div class="card-actions">
            <RouterLink :to="{ name: 'backups' }">
              {{ t("vue.backups.title") }}
            </RouterLink>
          </div>
        </div>
        <div v-if="backups.isPending.value" class="card-body">
          <SkeletonLines :widths="[5]" />
        </div>
        <div v-else-if="newest" class="card-body">
          <p class="mb-0">
            {{
              t("vue.status.last_backup", {
                name: newest.name,
                time: format(new Date(newest.created)),
                folder: backups.data.value?.folder ?? "",
              })
            }}
          </p>
          <p class="mb-0 mt-2 d-flex flex-wrap align-items-center gap-2">
            <template v-if="newest.checked">
              <StatusBadge
                :tone="newest.checked.sound ? 'success' : 'danger'"
                :label="t(newest.checked.sound ? 'vue.backups.sound' : 'vue.backups.damaged')"
              />
              <span class="text-secondary">{{ format(new Date(newest.checked.at)) }}</span>
            </template>
            <span v-else class="text-secondary">{{ t("vue.backups.unchecked") }}</span>
          </p>
        </div>
        <EmptyState v-else :icon="Archive" :title="t('vue.status.no_backup')" />
        <div v-if="report.data.value?.backup_key" class="card-footer">
          <p class="small text-secondary mb-1">
            {{ t("vue.status.backup_key") }}
          </p>
          <code>{{ report.data.value.backup_key }}</code>
        </div>
      </section>
    </div>

    <div v-if="report.data.value" class="card overview-charts">
      <div class="card-body">
        <StatusCharts :jobs="report.data.value.last_day.jobs" />
      </div>
    </div>

    <EventSummary v-if="admin" class="overview-events" />
  </div>
</template>
