<script setup lang="ts" generic="Input extends object">
// CSV export of a list (module `transfer`, DAT-06): `export <object>` runs as a job with the filters the page shows,
// the button waits for it, and then the browser saves the file with its own download function. The server removes the
// file once it was sent to its end, or five minutes after a download last began. Every table of a program has one, in
// the actions of its page, with the generated call of its list's export, such as `exportJob`.
import { FileSpreadsheet } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import { onBeforeUnmount, ref } from "vue";
import { type ExportReport, type JobQueued, type JobStatus, job } from "../api/generated";
import { problem, useFeedback } from "../app/feedback";
import { useTexts } from "../texts";
import { saveDownload } from "./upload";

const props = defineProps<{
  /** The generated call of the export, such as `exportJob`. */
  export: (input: Input, options?: { signal?: AbortSignal }) => Promise<ExportReport | JobQueued>;
  /** The filters of the list as the page shows it; paging is left out, every row is exported. */
  input?: Input;
  /** A smaller button, beside the filters of a table. */
  small?: boolean;
}>();

// The purpose of `transfer` that sends an export, and how often the job is asked about.
const EXPORT = "export";
const FIRST_WAIT_MS = 400;
const LONGEST_WAIT_MS = 3000;
const ENDED: readonly JobStatus["job"]["state"][] = ["finished", "failed", "stopped", "interrupted"];

const { t } = useTexts();
const feedback = useFeedback();
const busy = ref(false);
let stop = new AbortController();
onBeforeUnmount(() => stop.abort());

function pause(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const stopped = (): void => {
      clearTimeout(timer);
      reject(signal.reason);
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", stopped); // one listener per wait, not one per round
      resolve();
    }, ms);
    signal.addEventListener("abort", stopped, { once: true });
  });
}

/** Asks for the job until it ended, a little less often each time. */
async function ended(id: number, signal: AbortSignal): Promise<JobStatus> {
  let wait = FIRST_WAIT_MS;
  for (;;) {
    const status = await job({ job: id }, { signal });
    if (ENDED.includes(status.job.state)) {
      return status;
    }
    await pause(wait, signal);
    wait = Math.min(wait * 2, LONGEST_WAIT_MS);
  }
}

function isReport(value: unknown): value is ExportReport {
  return typeof value === "object" && value !== null && "file" in value && "rows" in value;
}

async function run(): Promise<void> {
  stop = new AbortController();
  busy.value = true;
  try {
    const answer = await props.export((props.input ?? {}) as Input, { signal: stop.signal });
    const report = "job" in answer ? await outcome(answer.job, stop.signal) : answer;
    if (report?.file) {
      saveDownload(EXPORT, report.file);
      feedback.notify(t("vue.transfer.export.ready", { rows: report.rows }));
    }
  } catch (error) {
    if (!stop.signal.aborted) {
      feedback.notify(problem(error, t), "danger");
    }
  } finally {
    busy.value = false;
  }
}

async function outcome(id: number, signal: AbortSignal): Promise<ExportReport | null> {
  const status = await ended(id, signal);
  if (isReport(status.result)) {
    return status.result;
  }
  feedback.notify(status.error?.message ?? t("vue.transfer.export.failed", { job: id }), "danger");
  return null;
}
</script>

<template>
  <BButton
    class="export-button"
    variant="outline-secondary"
    :size="small ? 'sm' : undefined"
    :disabled="busy"
    @click="run"
  >
    <FileSpreadsheet class="icon" aria-hidden="true" />
    {{ busy ? t("vue.transfer.export.busy") : t("vue.transfer.export.label") }}
  </BButton>
</template>
