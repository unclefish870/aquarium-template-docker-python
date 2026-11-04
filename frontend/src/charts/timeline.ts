// The jobs of the last day as bars on lanes (UI-13, block charts): each job that ran, from the start of its process to
// its end, on the first lane free at its start, so that the lanes show how many slots were in use at a time. A job
// that still runs reaches to now; one that ended without an end time, for example interrupted, to its last change.
import type { JobList } from "../api/generated";

type Job = JobList["jobs"][number];

/** One job as the timeline draws it, in milliseconds. */
export interface Bar {
  job: number;
  what: string;
  state: Job["state"];
  lane: number;
  from: number;
  to: number;
}

/** The bars of the jobs that ran between `since` and `now`, each on its lane, the earliest first. */
export function lanes(jobs: readonly Job[], since: number, now: number): Bar[] {
  const bars = jobs
    .filter((job) => job.started !== null)
    .map((job) => ({
      job: job.id,
      what: job.task ?? job.command.replace("_", " "),
      state: job.state,
      lane: 0,
      from: Math.max(Date.parse(job.started ?? ""), since),
      to:
        job.ended !== null
          ? Date.parse(job.ended)
          : job.state === "running"
            ? now
            : Date.parse(job.updated),
    }))
    .filter((bar) => bar.to > since)
    .sort((a, b) => a.from - b.from || a.job - b.job);
  const freeAt: number[] = [];
  for (const bar of bars) {
    const lane = freeAt.findIndex((end) => end <= bar.from);
    bar.lane = lane === -1 ? freeAt.length : lane;
    freeAt[bar.lane] = bar.to;
  }
  return bars;
}

/** The jobs of both lists once, by number: those that ended in the last day and those that run. */
export function together(...lists: readonly (readonly Job[])[]): Job[] {
  const found = new Map<number, Job>();
  for (const job of lists.flat()) {
    found.set(job.id, job);
  }
  return [...found.values()];
}
