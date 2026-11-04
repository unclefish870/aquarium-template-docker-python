// Polling (UI-02): fast while something changes, twice as slow after every unchanged answer, paused in a hidden tab;
// reading again after a change, where a read that a newer one replaced is no error.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { effectScope, nextTick, shallowRef } from "vue";
import { readAgain, usePolling } from "../../src/app/polling";

let hidden = false;

beforeEach(() => {
  vi.useFakeTimers({ now: 0 });
  hidden = false;
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() =>
    hidden ? "hidden" : "visible",
  );
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

/** A query whose answer changes only when the test says so; it records when it was asked. */
function query() {
  const data = shallowRef<object>({});
  const asked: number[] = [];
  let change = false;
  return {
    data,
    asked,
    changeNext: () => {
      change = true;
    },
    refetch: async () => {
      asked.push(Date.now());
      if (change) {
        data.value = {};
        change = false;
      }
    },
  };
}

function gaps(times: number[]): number[] {
  return times.slice(1).map((time, index) => time - (times[index] ?? 0));
}

describe("polling", () => {
  it("waits twice as long after every unchanged answer, up to the slowest", async () => {
    const polled = query();
    const scope = effectScope();
    scope.run(() => usePolling(polled, { fastest: 1_000, slowest: 4_000 }));
    await vi.advanceTimersByTimeAsync(20_000);
    scope.stop();
    expect(polled.asked[0]).toBe(1_000);
    expect(gaps(polled.asked).slice(0, 4)).toEqual([2_000, 4_000, 4_000, 4_000]);
  });

  it("is fast again once something changed", async () => {
    const polled = query();
    const scope = effectScope();
    scope.run(() => usePolling(polled, { fastest: 1_000, slowest: 8_000 }));
    await vi.advanceTimersByTimeAsync(7_000); // asked at 1, 3, 7 s
    polled.changeNext();
    await vi.advanceTimersByTimeAsync(8_000); // 15 s changed, so again at 16 s
    await vi.advanceTimersByTimeAsync(1_000);
    scope.stop();
    expect(polled.asked).toEqual([1_000, 3_000, 7_000, 15_000, 16_000]);
  });

  it("pauses in a hidden tab and asks at once when it is shown again", async () => {
    const polled = query();
    const scope = effectScope();
    scope.run(() => usePolling(polled, { fastest: 1_000, slowest: 4_000 }));
    hidden = true;
    document.dispatchEvent(new Event("visibilitychange"));
    await nextTick();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(polled.asked).toEqual([]);
    hidden = false;
    document.dispatchEvent(new Event("visibilitychange"));
    await nextTick();
    await vi.advanceTimersByTimeAsync(0);
    expect(polled.asked).toEqual([60_000]);
    scope.stop();
  });

  it("stops with its component", async () => {
    const polled = query();
    const scope = effectScope();
    scope.run(() => usePolling(polled, { fastest: 1_000 }));
    scope.stop();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(polled.asked).toEqual([]);
  });
});

describe("readAgain", () => {
  it("reads every named query, and a read a newer one aborted or a failed one is no error", async () => {
    const asked: unknown[] = [];
    const cache = {
      invalidateQueries: vi.fn(async (filters?: { key?: readonly unknown[] }) => {
        asked.push(filters?.key ?? "all");
        if (filters?.key?.[1] === "session") {
          throw new DOMException("signal is aborted without reason", "AbortError");
        }
        if (filters?.key?.[1] === "texts") {
          throw new Error("failed");
        }
      }),
    } as unknown as Parameters<typeof readAgain>[0];
    await expect(
      readAgain(cache, ["api", "session"], ["api", "texts"], ["api", "dir_job"]),
    ).resolves.toBeUndefined();
    await readAgain(cache);
    expect(asked).toEqual([["api", "session"], ["api", "texts"], ["api", "dir_job"], "all"]);
  });
});
