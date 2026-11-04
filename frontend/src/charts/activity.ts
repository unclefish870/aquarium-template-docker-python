// The last day of the program for the status page's charts (UI-13): the measured minutes through
// GET /api/v1/activity, polled with `after` like the events, and what the charts and their tables make of them.
// A minute without a measurement stays a gap, never a line drawn across it.
import { useQuery, useQueryCache } from "@pinia/colada";
import { type ActivityList, activity, keys } from "../api/generated";
import { usePolling } from "../app/polling";

export type Sample = ActivityList["samples"][number];

/** One measured minute, as the charts draw it. */
export interface Minute {
  at: number;
  /** Share of the memory limit in use, percent; `null` when it could not be read. */
  memory: number | null;
  pressure: number | null;
  stage: number | null;
  running: number;
  waiting: number;
  requests: number | null;
}

const MINUTE = 60_000;
export const DAY = 24 * 60 * MINUTE;
const QUARTER = 15 * MINUTE;

export function minuteOf(sample: Sample): Minute {
  const limit = sample.memory_limit;
  const used = sample.memory_used;
  return {
    at: Date.parse(sample.at),
    memory: used !== null && limit ? (100 * used) / limit : null,
    pressure: sample.memory_pressure,
    stage: sample.stage,
    running: sample.jobs_running,
    waiting: sample.jobs_waiting,
    requests: sample.requests,
  };
}

/** The known samples with the new ones at the end, none older than a day before the newest. */
export function added(known: ActivityList | undefined, answer: ActivityList): ActivityList {
  if (known !== undefined && answer.samples.length === 0) {
    return known;
  }
  const samples = [...(known?.samples ?? []), ...answer.samples];
  const newest = Date.parse(samples.at(-1)?.at ?? "");
  return { ...answer, samples: samples.filter((sample) => Date.parse(sample.at) > newest - DAY) };
}

/** The points of one line, with a `null` where a minute is missing, so that ECharts leaves a gap. */
export function line(
  minutes: readonly Minute[],
  value: (minute: Minute) => number | null,
): [number, number | null][] {
  const points: [number, number | null][] = [];
  let before: number | undefined;
  for (const minute of minutes) {
    if (before !== undefined && minute.at - before > MINUTE) {
      points.push([before + MINUTE, null]);
    }
    points.push([minute.at, value(minute)]);
    before = minute.at;
  }
  return points;
}

/** The stretches in which the emergency mode was on, with their highest stage. */
export function stages(minutes: readonly Minute[]): { from: number; to: number; stage: number }[] {
  const found: { from: number; to: number; stage: number }[] = [];
  for (const minute of minutes) {
    const last = found.at(-1);
    if (minute.stage === null || minute.stage === 0) {
      continue;
    }
    if (last !== undefined && minute.at - last.to <= MINUTE) {
      last.to = minute.at + MINUTE;
      last.stage = Math.max(last.stage, minute.stage);
    } else {
      found.push({ from: minute.at, to: minute.at + MINUTE, stage: minute.stage });
    }
  }
  return found;
}

/** A quarter of an hour of the table: the highest values in it, and the requests summed. */
export interface Quarter {
  from: number;
  memory: number | null;
  pressure: number | null;
  stage: number | null;
  running: number;
  waiting: number;
  requests: number;
}

const highest = (values: (number | null)[]): number | null => {
  const known = values.filter((value): value is number => value !== null);
  return known.length === 0 ? null : Math.max(...known);
};

/** The minutes by quarter of an hour, oldest first; quarters without a measurement are left out. */
export function quarters(minutes: readonly Minute[]): Quarter[] {
  const groups = new Map<number, Minute[]>();
  for (const minute of minutes) {
    const from = minute.at - (minute.at % QUARTER);
    groups.set(from, [...(groups.get(from) ?? []), minute]);
  }
  return [...groups].map(([from, group]) => ({
    from,
    memory: highest(group.map((minute) => minute.memory)),
    pressure: highest(group.map((minute) => minute.pressure)),
    stage: highest(group.map((minute) => minute.stage)),
    running: Math.max(...group.map((minute) => minute.running)),
    waiting: Math.max(...group.map((minute) => minute.waiting)),
    requests: group.reduce((sum, minute) => sum + (minute.requests ?? 0), 0),
  }));
}

/** The measured minutes of the last day, polled while the status page is open. */
export function useActivity() {
  const cache = useQueryCache();
  const key = keys.activity();
  const query = useQuery({
    key,
    refetchOnMount: "always",
    query: async ({ signal }) => {
      const known = cache.getQueryData<ActivityList>(key);
      const after = known?.last ?? undefined;
      const answer = await activity(after === undefined ? {} : { after }, { signal });
      return added(known, answer);
    },
  });
  usePolling(query);
  return query;
}
