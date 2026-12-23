// Stop, continue, repeat, approve and reject a job (DAT-10): the call, its message through notify() (UI-07), busy while it runs, and
// the lists and the job read again afterward, also when the call failed.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useJobActions } from "../../src/app/job-actions";

const mocked = vi.hoisted(() => ({
  cache: { name: "cache" },
  notify: vi.fn(),
  readAgain: vi.fn(async () => undefined),
  stopJob: vi.fn(),
  contJob: vi.fn(),
  retryJob: vi.fn(),
  approveJob: vi.fn(),
  rejectJob: vi.fn(),
}));

vi.mock("@pinia/colada", () => ({ useQueryCache: () => mocked.cache }));
vi.mock("../../src/api/generated", () => ({
  stopJob: mocked.stopJob,
  contJob: mocked.contJob,
  retryJob: mocked.retryJob,
  approveJob: mocked.approveJob,
  rejectJob: mocked.rejectJob,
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
    mocked.stopJob.mockResolvedValue({ state: "running", approval: null });
    await useJobActions().stop(7);
    expect(mocked.stopJob).toHaveBeenCalledWith({ job: 7 });
    expect(mocked.notify).toHaveBeenCalledWith('jobs.stop.running {"job":7}');
  });

  it("say of a job that waited for an approval that it no longer does", async () => {
    mocked.stopJob.mockResolvedValue({ state: "queued", approval: { id: "q" } });
    await useJobActions().stop(7);
    expect(mocked.notify).toHaveBeenCalledWith('jobs.stop.waiting {"job":7}');
  });

  it("approve the question that was read, with an input only where it asks for one", async () => {
    mocked.approveJob.mockResolvedValue(undefined);
    const actions = useJobActions();
    await actions.approve(5, "q1");
    expect(mocked.approveJob).toHaveBeenLastCalledWith({ job: 5, request: "q1" });
    await actions.approve(5, "q2", "a.txt");
    expect(mocked.approveJob).toHaveBeenLastCalledWith({ job: 5, request: "q2", input: "a.txt" });
    expect(mocked.notify).toHaveBeenLastCalledWith('jobs.approved {"job":5}');
  });

  it("reject a job and say so", async () => {
    mocked.rejectJob.mockResolvedValue(undefined);
    await useJobActions().reject(6);
    expect(mocked.rejectJob).toHaveBeenCalledWith({ job: 6 });
    expect(mocked.notify).toHaveBeenCalledWith('jobs.rejected {"job":6}');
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
