// The output of a job (DAT-10) through GET /api/v1/jobs/<id>/output, polled (UI-02): the first call gets every kept
// line, every later one only those after the last it knows, which the query adds at the end.
import { useQuery, useQueryCache } from "@pinia/colada";
import { computed, type MaybeRefOrGetter, toValue } from "vue";
import { type JobOutput, jobOutput, keys } from "../api/generated";
import { usePolling } from "../app/polling";

/** The newest lines a job keeps, as the server does. */
export const KEPT_LINES = 10_000;

/** The known lines with the new ones at the end; the same object when nothing new came. */
export function appended(known: JobOutput | undefined, answer: JobOutput): JobOutput {
  if (known !== undefined && answer.lines.length === 0 && answer.removed === known.removed) {
    return known;
  }
  // The server keeps the same newest lines and counts the dropped ones itself.
  const lines = [...(known?.lines ?? []), ...answer.lines].slice(-KEPT_LINES);
  return { ...answer, lines };
}

/** The output of one job, polled while the calling view is open. */
export function useJobOutput(job: MaybeRefOrGetter<number>) {
  const cache = useQueryCache();
  const key = computed(() => keys.jobOutput({ job: toValue(job) }));
  const query = useQuery({
    key,
    refetchOnMount: "always",
    query: async ({ signal }) => {
      const known = cache.getQueryData<JobOutput>(key.value);
      const after = known?.last ?? 0;
      const answer = await jobOutput({ job: toValue(job), after }, { signal });
      return appended(known, answer);
    },
  });
  usePolling(query);
  return query;
}
