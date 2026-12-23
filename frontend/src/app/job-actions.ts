// Stop, continue, repeat, approve and reject a job (DAT-10) from any view: the call, its message through notify() (UI-07), and the
// lists and the job read again, so that the new state shows at once instead of with the next poll.
import { useQueryCache } from "@pinia/colada";
import { ref } from "vue";
import { approveJob, contJob, rejectJob, retryJob, stopJob } from "../api/generated";
import { problem, useFeedback } from "./feedback";
import { shownState } from "./jobs";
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
      run(async () => t(`jobs.stop.${shownState(await stopJob({ job }))}`, { job })),
    /** `cont job`: an interrupted job goes back into the queue. */
    cont: (job: number) =>
      run(async () => {
        await contJob({ job });
        return t("vue.jobs.continued", { job });
      }),
    /** `retry job`: the failed items of a job run again. */
    retry: (job: number) =>
      run(async () => {
        await retryJob({ job });
        return t("vue.jobs.retried", { job });
      }),
    /** `approve job`: the job that asked `request` goes on, with what the question asked to enter. */
    approve: (job: number, request: string, input?: string) =>
      run(async () => {
        await approveJob({ job, request, ...(input === undefined ? {} : { input }) });
        return t("jobs.approved", { job });
      }),
    /** `reject job`: the job that asked is stopped. */
    reject: (job: number) =>
      run(async () => {
        await rejectJob({ job });
        return t("jobs.rejected", { job });
      }),
  };
}
