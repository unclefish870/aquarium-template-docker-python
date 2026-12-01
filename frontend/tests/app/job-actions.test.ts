// Stop, continue and repeat a job (DAT-10): the call, its message through notify() (UI-07), busy while it runs, and
// the lists and the job read again afterwards, also when the call failed.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useJobActions } from "../../src/app/job-actions";

const mocked = vi.hoisted(() => ({
  cache: { name: "cache" },
  notify: vi.fn(),
  readAgain: vi.fn(async () => undefined),
  stopJob: vi.fn(),
  contJob: vi.fn(),
  retryJob: vi.fn(),
}));

vi.mock("@pinia/colada", () => ({ useQueryCache: () => mocked.cache }));
vi.mock("../../src/api/generated", () => ({
  stopJob: mocked.stopJob,
  contJob: mocked.contJob,
  retryJob: mocked.retryJob,
}));
vi.mock("../../src/app/feedback", () => ({
  useFeedback: () => ({ notify: mocked.notify }),
  problem: (error: Error) => `problem: ${error.message}`,
}));
vi.mock("../../src/app/polling", () => ({ readAgain: mocked.readAgain }));
vi.mock("../../src/app/session", () => ({
  useTexts: () => ({ t: (key: string, values: object) => `${key} ${JSON.stringify(values)}` }),
}));

const READ_AGAIN = [
  ["api", "dir_job"],
  ["api", "type_job"],
  ["api", "job"],
  ["api", "status"],
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("job actions", () => {
  it("stop a job and say the state it reached", async () => {
    mocked.stopJob.mockResolvedValue({ state: "stopping" });
    await useJobActions().stop(7);
    expect(mocked.stopJob).toHaveBeenCalledWith({ job: 7 });
    expect(mocked.notify).toHaveBeenCalledWith('jobs.stop.stopping {"job":7}');
  });

  it("continue a job and say so", async () => {
    mocked.contJob.mockResolvedValue(undefined);
    await useJobActions().cont(8);
    expect(mocked.contJob).toHaveBeenCalledWith({ job: 8 });
    expect(mocked.notify).toHaveBeenCalledWith('vue.jobs.continued {"job":8}');
  });

  it("repeat the failed items of a job and say so", async () => {
    mocked.retryJob.mockResolvedValue(undefined);
    await useJobActions().retry(9);
    expect(mocked.retryJob).toHaveBeenCalledWith({ job: 9 });
    expect(mocked.notify).toHaveBeenCalledWith('vue.jobs.retried {"job":9}');
  });

  it("are busy while the call runs and read the lists and the job again after it", async () => {
    let answer: (value: undefined) => void = () => undefined;
    mocked.contJob.mockReturnValue(
      new Promise<undefined>((resolve) => {
        answer = resolve;
      }),
    );
    const actions = useJobActions();
    expect(actions.busy.value).toBe(false);
    const running = actions.cont(3);
    expect(actions.busy.value).toBe(true);
    expect(mocked.readAgain).not.toHaveBeenCalled();
    answer(undefined);
    await running;
    expect(actions.busy.value).toBe(false);
    expect(mocked.readAgain).toHaveBeenCalledWith(mocked.cache, ...READ_AGAIN);
  });

  it("say a failed call as a danger and still read again", async () => {
    mocked.retryJob.mockRejectedValue(new Error("gone"));
    const actions = useJobActions();
    await actions.retry(4);
    expect(mocked.notify).toHaveBeenCalledExactlyOnceWith("problem: gone", "danger");
    expect(actions.busy.value).toBe(false);
    expect(mocked.readAgain).toHaveBeenCalledWith(mocked.cache, ...READ_AGAIN);
  });
});
