// The jobs as the views show them (DAT-10): lists through `dir job`, polled (UI-02), the state as a badge whose text
// says it too (UI-14), and which of stop, continue and repeat an account may use. The server checks every call
// again; an account that is no administrator stops and continues only its own jobs.
import { useQuery } from "@pinia/colada";
import { computed, type MaybeRefOrGetter, toValue } from "vue";
import { type DirJobInput, dirJob, type JobList, keys, type Session } from "../api/generated";
import type { Params } from "../texts";
import { usePolling } from "./polling";

export type Job = JobList["jobs"][number];
export type JobState = Job["state"];
/** The state as people see it: a queued job that asks for an approval is `waiting`. */
export type ShownState = JobState | "waiting";

export const STATES: readonly ShownState[] = [
  "queued",
  "waiting",
  "running",
  "interrupted",
  "stopped",
  "failed",
  "finished",
];

/** The color of a state's badge; the badge says the state in words too (UI-14). */
export const BADGE = {
  queued: "secondary",
  waiting: "warning",
  running: "primary",
  interrupted: "warning",
  stopped: "secondary",
  failed: "danger",
  finished: "success",
} as const satisfies Readonly<Record<ShownState, string>>;

/** The state a view shows: the API keeps `queued` for a job that waits for an approval and fills `approval`. */
export function shownState(job: Pick<Job, "state" | "approval">): ShownState {
  return job.approval === null ? job.state : "waiting";
}

/** How far an item job is: items handled of all; `null` for a job without items. */
export function progress(
  job: Pick<Job, "counts" | "task">,
): { handled: number; total: number } | null {
  const { pending, done, skipped, failed } = job.counts;
  const total = pending + done + skipped + failed;
  return job.task === null || total === 0 ? null : { handled: total - pending, total };
}

/**
 * What a job uses (UI-13): now while it runs, on average and at the peak once its process ended; a percentage of one core
 * and megabytes, as `type job` writes them. `null` before the first measurement.
 */
export function load(
  job: Pick<Job, "cpu" | "memory" | "state">,
): { text: string; params: Params } | null {
  if (job.cpu === null || job.memory === null) {
    return null;
  }
  return {
    text: job.state === "running" ? "jobs.load_now" : "jobs.load_ended",
    params: { cpu: Math.round(job.cpu), memory: Math.round(job.memory / 100_000) / 10 },
  };
}

type Account = Session["account"];

function own(job: Pick<Job, "actor">, account: Account): boolean {
  return account.admin || job.actor === account.name;
}

/** Whether the account may stop the job: one that waits or runs, its own or as an administrator. */
export function stoppable(job: Pick<Job, "actor" | "state">, account: Account): boolean {
  return (job.state === "queued" || job.state === "running") && own(job, account);
}

/** Whether the account may answer the question a job waits with (`approve job`, `reject job`). */
export function decidable(job: Pick<Job, "actor" | "approval">, account: Account): boolean {
  return job.approval !== null && own(job, account);
}

/** Whether the account may continue the job: an interrupted one (`cont job`). */
export function continuable(job: Pick<Job, "actor" | "state">, account: Account): boolean {
  return job.state === "interrupted" && own(job, account);
}

/** Whether the account may repeat the job's failed items (`retry job`): an item job with failed items. */
export function retryable(
  job: Pick<Job, "actor" | "state" | "task" | "counts">,
  account: Account,
): boolean {
  return job.state === "failed" && job.task !== null && job.counts.failed > 0 && own(job, account);
}

/** What the job runs, as the CLI writes it: the task of an item job, else the command. */
export function what(job: Pick<Job, "command" | "task">): string {
  return job.task ?? job.command.replace("_", " ");
}

/** The jobs of a filter, newest first, polled while the calling view is open. */
export function useJobList(filter: MaybeRefOrGetter<DirJobInput>) {
  const query = useQuery({
    key: computed(() => keys.dirJob(toValue(filter))),
    query: ({ signal }) => dirJob(toValue(filter), { signal }),
  });
  usePolling(query);
  return query;
}

/** The values of a stored message as the texts take them: yes/no and nothing as words. */
export function messageParams(
  params: Readonly<Record<string, string | number | boolean | null>>,
): Params {
  return Object.fromEntries(
    Object.entries(params).map(([name, value]) => [
      name,
      typeof value === "string" || typeof value === "number" ? value : String(value),
    ]),
  );
}
