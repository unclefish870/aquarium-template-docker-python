// Signals outside the page (STK-02): the number of the user's waiting and running jobs in the tab's title and on
// the app icon, a red dot on the tab's icon after a failure until the list of jobs is seen, and each job that ended
// handed on once; the jobs of other accounts count for nothing.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JobList } from "../../src/api/generated";
import {
  ALERT_ICON,
  badge,
  ended,
  ICON,
  numbered,
  onJobEnded,
  SEEN,
  supported,
} from "../../src/app/signals";
import { activeUploads } from "../../src/transfer/upload";
import { job, server } from "../server";
import { mountApp, unmountAll } from "./mount";

type Job = JobList["jobs"][number];

beforeEach(() => {
  document.head.insertAdjacentHTML("beforeend", `<link rel="icon" href="${ICON}">`);
});
afterEach(async () => {
  unmountAll();
  // VueUse writes `localStorage` after a tick: a write of this test must land before the clean-up, not in the next.
  await flushPromises();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  activeUploads.value = 0;
  for (const name of ["wakeLock", "locks"]) {
    Reflect.deleteProperty(navigator, name);
  }
  Reflect.deleteProperty(document, "visibilityState");
  localStorage.clear();
  document.head.querySelector('link[rel="icon"]')?.remove();
  document.title = "";
});

const icon = () =>
  document.head.querySelector<HTMLLinkElement>('link[rel="icon"]')?.getAttribute("href");

/** Answers `dir job` with these jobs, as changed later by `next()`. */
function jobs(first: Job[]) {
  let now = first;
  server.use(
    http.get("/api/v1/dir/job", () =>
      HttpResponse.json({ schema_version: 1, jobs: now, next: null }),
    ),
  );
  return (next: Job[]) => {
    now = next;
  };
}

/** Gives the browser a property it lacks in jsdom, for this test (removed after each). */
function provide(target: object, name: string, value: unknown): void {
  Object.defineProperty(target, name, { value, configurable: true });
}

/** Counts the calls of `dir job` the signals make (`limit=50`). */
function counted(list: Job[]) {
  const calls = { count: 0 };
  server.use(
    http.get("/api/v1/dir/job", ({ request }) => {
      if (new URL(request.url).searchParams.get("limit") === "50") {
        calls.count += 1;
      }
      return HttpResponse.json({ schema_version: 1, jobs: list, next: null });
    }),
  );
  return calls;
}

/** Moves the fake clock past the next poll of a changed list (FASTEST, polling.ts); the test starts the clock. */
const nextPoll = () => vi.advanceTimersByTimeAsync(2_200);

/** A fake clock that still runs, so that the requests of msw are answered, and is moved on by `nextPoll`. */
const fakeClock = () => vi.useFakeTimers({ shouldAdvanceTime: true });

describe("the title", () => {
  it("starts with the number of jobs that wait or run, and is the title alone without one", () => {
    expect(numbered("Jobs · aquarium", 2)).toBe("(2) Jobs · aquarium");
    expect(numbered("(2) Jobs · aquarium", 1)).toBe("(1) Jobs · aquarium");
    expect(numbered("(1) Jobs · aquarium", 0)).toBe("Jobs · aquarium");
  });

  it("counts the user's own jobs only", async () => {
    jobs([
      job({ id: 1, state: "running" }),
      job({ id: 2, state: "queued" }),
      job({ id: 3, state: "running", actor: "ben" }),
      job({ id: 4, state: "finished" }),
    ]);
    await mountApp("/");
    await flushPromises();
    await flushPromises();
    expect(document.title).toBe("(2) Status · aquarium");
  });
});

describe("the jobs that ended", () => {
  const since = Date.parse("2026-10-29T12:00:00+00:00");

  it("are those that waited or ran before, and new ones that ended after the start", () => {
    const before = new Map<number, Job["state"]>([
      [1, "running"],
      [2, "queued"],
      [3, "finished"],
      [4, "running"],
    ]);
    const now = [
      job({ id: 1, state: "finished" }),
      job({ id: 2, state: "failed" }),
      job({ id: 3, state: "finished" }),
      job({ id: 4, state: "running" }),
      job({ id: 5, state: "failed", ended: "2026-10-29T12:05:00+00:00" }),
      job({ id: 6, state: "finished", ended: "2026-10-29T11:00:00+00:00" }),
      job({ id: 7, state: "stopped", ended: "2026-10-29T12:05:00+00:00" }),
    ];
    expect(ended(before, now, since).map((one) => one.id)).toEqual([1, 2, 5]);
  });

  it("are none at the first look", () => {
    expect(
      ended(null, [job({ state: "failed", ended: "2026-10-29T12:05:00+00:00" })], since),
    ).toEqual([]);
  });

  it("are handed on once each, and the number leaves the title", async () => {
    fakeClock();
    const heard: number[] = [];
    const listening = onJobEnded((one) => {
      heard.push(one.id);
    });
    const change = jobs([job({ id: 1, state: "running", task: "scan" })]);
    await mountApp("/");
    await vi.waitFor(() => expect(document.title).toMatch(/^\(1\) /));
    change([job({ id: 1, state: "finished", task: "scan" })]);
    await nextPoll();
    await flushPromises();
    expect(heard).toEqual([1]);
    await nextPoll();
    await flushPromises();
    expect(heard).toEqual([1]);
    expect(document.title).not.toMatch(/^\(\d+\) /);
    listening.off();
  });
});

describe("the tab's icon", () => {
  it("gets a red dot after a failure until the list of jobs is seen", async () => {
    localStorage.setItem(SEEN, "2026-10-29T00:00:00.000Z");
    jobs([job({ id: 1, state: "failed", ended: "2026-10-29T12:00:00+00:00" })]);
    const { router } = await mountApp("/");
    await flushPromises();
    await flushPromises();
    expect(icon()).toBe(ALERT_ICON);
    await router.push("/jobs");
    await flushPromises();
    expect(icon()).toBe(ICON);
  });

  it("counts the first visit as seen, so that older failures bring no dot", async () => {
    jobs([job({ id: 1, state: "failed", ended: "2026-10-29T12:00:00+00:00" })]);
    // The wall clock, as `new Date()` in signals.ts reads it: tests/setup.ts makes `Date.now` count on from the
    // start, and after a long run the two differ by the steps a virtual machine's clock took (WSL).
    const before = new Date().getTime();
    await mountApp("/");
    await flushPromises();
    await flushPromises();
    expect(icon()).toBe(ICON);
    expect(Date.parse(localStorage.getItem(SEEN) ?? "")).toBeGreaterThanOrEqual(before - 1_000);
  });

  it("takes no dot from a failure without an end, or one seen already", async () => {
    localStorage.setItem(SEEN, "2026-10-29T13:00:00.000Z");
    jobs([
      job({ id: 1, state: "failed", ended: null }),
      job({ id: 2, state: "failed", ended: "2026-10-29T12:00:00+00:00" }),
      job({ id: 3, state: "finished", ended: "2026-10-29T14:00:00+00:00" }),
    ]);
    document.head
      .querySelector<HTMLLinkElement>('link[rel="icon"]')
      ?.setAttribute("href", ALERT_ICON);
    await mountApp("/");
    await flushPromises();
    await flushPromises();
    expect(icon()).toBe(ICON); // set back at the start, too
  });

  it("stays the program's after a failure of another account", async () => {
    localStorage.setItem(SEEN, "2026-10-29T00:00:00.000Z");
    jobs([job({ id: 1, state: "failed", actor: "ben", ended: "2026-10-29T12:00:00+00:00" })]);
    await mountApp("/");
    await flushPromises();
    await flushPromises();
    expect(icon()).toBe(ICON);
  });
});

describe("the app icon's badge", () => {
  it("is missing in a browser without it, and does nothing there", () => {
    expect(supported()).toMatchObject({ badge: false });
    expect(() => badge(2)).not.toThrow();
  });

  it("shows the number, and clears it at 0", () => {
    const setAppBadge = vi.fn(async () => undefined);
    const clearAppBadge = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { ...navigator, setAppBadge, clearAppBadge });
    badge(3);
    badge(0);
    expect(setAppBadge).toHaveBeenCalledWith(3);
    expect(clearAppBadge).toHaveBeenCalledTimes(1);
  });
});

describe("the screen", () => {
  function wakeLock() {
    const sentinel = Object.assign(new EventTarget(), {
      type: "screen",
      release: vi.fn(async () => undefined),
    });
    const request = vi.fn(async () => sentinel);
    provide(navigator, "wakeLock", { request });
    provide(document, "visibilityState", "visible");
    return { request, release: sentinel.release };
  }

  it("stays awake while a restore of the user waits or runs", async () => {
    fakeClock();
    const { request, release } = wakeLock();
    const change = jobs([job({ id: 1, command: "restore", task: null, state: "running" })]);
    await mountApp("/");
    await vi.waitFor(() => expect(request).toHaveBeenCalledWith("screen"));
    change([job({ id: 1, command: "restore", task: null, state: "finished" })]);
    await nextPoll();
    await vi.waitFor(() => expect(release).toHaveBeenCalled());
  });

  it("may sleep while other jobs run, or another account restores", async () => {
    const { request } = wakeLock();
    jobs([
      job({ id: 1, state: "running" }),
      job({ id: 2, command: "restore", task: null, state: "queued", actor: "ben" }),
      job({ id: 3, command: "restore", task: null, state: "failed" }),
    ]);
    await mountApp("/");
    await flushPromises();
    await flushPromises();
    expect(request).not.toHaveBeenCalled();
  });

  it("stays awake from the start while an upload sends, and a refusal does not matter", async () => {
    const { request } = wakeLock();
    request.mockRejectedValueOnce(new DOMException("battery saver", "NotAllowedError"));
    activeUploads.value = 1;
    jobs([]);
    await mountApp("/");
    await vi.waitFor(() => expect(request).toHaveBeenCalledWith("screen"));
  });
});

describe("a hidden tab", () => {
  it("asks for the jobs every 15 seconds while one of the user's waits or runs", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = counted([job({ id: 1, state: "queued" })]);
    await mountApp("/");
    await vi.waitFor(() => expect(calls.count).toBeGreaterThan(0));
    provide(document, "visibilityState", "hidden");
    document.dispatchEvent(new Event("visibilitychange"));
    const before = calls.count;
    await vi.advanceTimersByTimeAsync(15_100);
    expect(calls.count).toBe(before + 1);
  });

  it("asks nothing while none waits or runs", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = counted([
      job({ id: 1, state: "finished" }),
      job({ id: 2, state: "running", actor: "ben" }),
    ]);
    await mountApp("/");
    await vi.waitFor(() => expect(calls.count).toBeGreaterThan(0));
    provide(document, "visibilityState", "hidden");
    document.dispatchEvent(new Event("visibilitychange"));
    const before = calls.count;
    await vi.advanceTimersByTimeAsync(31_000);
    expect(calls.count).toBe(before);
  });
});

describe("of several tabs", () => {
  async function handedOn(request: (name: string, held: () => Promise<void>) => Promise<void>) {
    fakeClock();
    provide(navigator, "locks", { request });
    const heard: number[] = [];
    const listening = onJobEnded((one) => {
      heard.push(one.id);
    });
    const change = jobs([job({ id: 1, state: "running" })]);
    await mountApp("/");
    await vi.waitFor(() => expect(document.title).toMatch(/^\(1\) /));
    change([job({ id: 1, state: "finished" })]);
    await nextPoll();
    await flushPromises();
    listening.off();
    return heard;
  }

  it("the one with the lock hands each job that ended on", async () => {
    expect(await handedOn((_name, held) => held())).toEqual([1]);
  });

  it("the others do not", async () => {
    expect(await handedOn(() => new Promise<void>(() => undefined))).toEqual([]);
  });

  it("each does, when the browser refuses the lock", async () => {
    expect(await handedOn(() => Promise.reject(new Error("no locks here")))).toEqual([1]);
  });
});
