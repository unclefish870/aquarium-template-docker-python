// The jobs as the views show them (DAT-10): how far an item job is, what it uses, which of stop, continue and
// repeat an account may use, and the values of a stored message.
import { describe, expect, it } from "vitest";
import {
  BADGE,
  continuable,
  decidable,
  load,
  messageParams,
  progress,
  retryable,
  type ShownState,
  STATES,
  shownState,
  stoppable,
  what,
} from "../../src/app/jobs";
import { job, MEMBER, question, SESSION } from "../server";

const ADMIN = SESSION.account; // ada, administrator
const BEN = MEMBER.account; // ben, no administrator

describe("a job", () => {
  it("has every state in the order of its life, each with a badge", () => {
    expect(STATES).toEqual([
      "queued",
      "waiting",
      "running",
      "interrupted",
      "stopped",
      "failed",
      "finished",
    ]);
    expect(Object.keys(BADGE).sort()).toEqual([...STATES].sort());
  });

  it("is shown as waiting while it asks for an approval, whatever the API calls it", () => {
    expect(shownState(job({ state: "queued" }))).toBe("queued");
    expect(shownState(job({ state: "queued", approval: question() }))).toBe("waiting");
  });

  it("counts every item but the pending ones as handled", () => {
    const counts = { pending: 6, done: 3, skipped: 2, failed: 1 };
    expect(progress(job({ counts }))).toEqual({ handled: 6, total: 12 });
    expect(progress(job({ counts: { pending: 0, done: 0, skipped: 0, failed: 0 } }))).toBeNull();
    expect(progress(job({ task: null, counts }))).toBeNull(); // no item job
    expect(progress(job({ counts: { pending: 0, done: 0, skipped: 0, failed: 2 } }))).toEqual({
      handled: 2,
      total: 2,
    });
  });

  it("uses a share of a core and megabytes, now while it runs, else at the end", () => {
    expect(load(job({ cpu: 85.5, memory: 412_300_000 }))).toEqual({
      text: "jobs.load_now",
      params: { cpu: 86, memory: 412.3 },
    });
    expect(load(job({ state: "finished", cpu: 12.4, memory: 5_049_999 }))?.text).toBe(
      "jobs.load_ended",
    );
    expect(load(job({ cpu: null }))).toBeNull();
    expect(load(job({ memory: null }))).toBeNull();
  });

  it("is named by its task, or by its command as the CLI writes it", () => {
    expect(what(job())).toBe("scan");
    expect(what(job({ task: null, command: "export_job" }))).toBe("export job");
  });
});

/** A job as the API gives it: one that waits for an approval is `queued` with its question. */
const inState = (state: ShownState, actor: string | null) =>
  state === "waiting"
    ? job({ state: "queued", approval: question(), actor })
    : job({ state, actor });

describe("an account", () => {
  it("stops a job that waits or runs: its own, or any as an administrator", () => {
    const allowed = (account: typeof ADMIN, actor: string | null) =>
      STATES.filter((state) => stoppable(inState(state, actor), account));
    expect(allowed(BEN, "ben")).toEqual(["queued", "waiting", "running"]);
    expect(allowed(BEN, "ada")).toEqual([]);
    expect(allowed(BEN, null)).toEqual([]);
    expect(allowed(ADMIN, "ben")).toEqual(["queued", "waiting", "running"]);
  });

  it("answers the question of a waiting job: its own, or any as an administrator", () => {
    const allowed = (account: typeof ADMIN, actor: string | null) =>
      STATES.filter((state) => decidable(inState(state, actor), account));
    expect(allowed(BEN, "ben")).toEqual(["waiting"]);
    expect(allowed(BEN, "ada")).toEqual([]);
    expect(allowed(ADMIN, null)).toEqual(["waiting"]);
  });

  it("continues an interrupted job: its own, or any as an administrator", () => {
    const allowed = (account: typeof ADMIN, actor: string | null) =>
      STATES.filter((state) => continuable(inState(state, actor), account));
    expect(allowed(BEN, "ben")).toEqual(["interrupted"]);
    expect(allowed(BEN, "ada")).toEqual([]);
    expect(allowed(ADMIN, "ben")).toEqual(["interrupted"]);
  });

  it("repeats the failed items of a failed item job that has some", () => {
    const failed = job({ state: "failed", actor: "ben" });
    expect(STATES.filter((state) => retryable({ ...inState(state, "ben") }, BEN))).toEqual([
      "failed",
    ]);
    expect(retryable(failed, ADMIN)).toBe(true);
    expect(retryable({ ...failed, actor: "ada" }, BEN)).toBe(false);
    expect(retryable({ ...failed, task: null }, BEN)).toBe(false);
    expect(retryable({ ...failed, counts: { ...failed.counts, failed: 0 } }, BEN)).toBe(false);
  });
});

describe("a stored message", () => {
  it("keeps texts and numbers and says yes, no and nothing in words", () => {
    expect(messageParams({ path: "a.jpg", size: 3, done: true, kept: false, left: null })).toEqual({
      path: "a.jpg",
      size: 3,
      done: "true",
      kept: "false",
      left: "null",
    });
    expect(messageParams({})).toEqual({});
  });
});
