// Stop, continue and repeat a job (DAT-10) from any view: the call, its message through notify() (UI-07), and the
// lists and the job read again, so that the new state shows at once instead of with the next poll.
import { useQueryCache } from "@pinia/colada";
import { ref } from "vue";
import { resumeJob, retryJob, stopJob } from "../api/generated";
import { problem, useFeedback } from "./feedback";
import { readAgain } from "./polling";
import { useTexts } from "./session";

// The reading calls whose answers a changed job makes old.
const AFFECTED = ["dir_job", "type_job", "job", "status"] as const;

export function useJobActions() {
  const { t } = useTexts();
  const feedback = useFeedback();
  const cache = useQueryCache();
  const busy = ref(false);

  async function run(call: () => Promise<string>): Promise<void> {
    busy.value = true;
    try {
      feedback.notify(await call());
    } catch (error) {
      feedback.notify(problem(error, t), "danger");
    } finally {
      busy.value = false;
      await readAgain(cache, ...AFFECTED.map((name) => ["api", name]));
    }
  }

  return {
    busy,
    /** `stop job`: a waiting job leaves the queue, a running one stops after its current items. */
    stop: (job: number) =>
      run(async () => t(`jobs.stop.${(await stopJob({ job })).state}`, { job })),
    /** `resume job`: an interrupted job goes back into the queue. */
    resume: (job: number) =>
      run(async () => {
        await resumeJob({ job });
        return t("vue.jobs.resumed", { job });
      }),
    /** `retry job`: the failed items of a job run again. */
    retry: (job: number) =>
      run(async () => {
        await retryJob({ job });
        return t("vue.jobs.retried", { job });
      }),
  };
}
