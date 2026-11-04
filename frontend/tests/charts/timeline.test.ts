// The jobs of the last day on lanes (UI-13): each on the first lane free at its start, a running one to now, an ended
// one without an end to its last change, and nothing of what never ran or ended before the day.
import { describe, expect, it } from "vitest";
import { lanes, together } from "../../src/charts/timeline";
import { job } from "../server";

const HOUR = 3_600_000;
const NOW = Date.parse("2026-10-29T12:00:00+00:00");
const SINCE = NOW - 24 * HOUR;
const at = (hours: number) => new Date(NOW - hours * HOUR).toISOString();

describe("the lanes of the jobs", () => {
  it("put each job on the first lane free at its start, so that they count the slots in use", () => {
    const bars = lanes(
      [
        job({ id: 1, state: "finished", started: at(5), ended: at(3) }),
        job({ id: 2, state: "failed", started: at(4), ended: at(2) }),
        job({ id: 3, state: "finished", started: at(3), ended: at(1) }),
        job({ id: 4, state: "running", started: at(1), ended: null }),
      ],
      SINCE,
      NOW,
    );
    expect(bars.map((bar) => [bar.job, bar.lane])).toEqual([
      [1, 0],
      [2, 1],
      [3, 0],
      [4, 0], // lane 0 is free again the moment job 3 ends
    ]);
    expect(bars.at(-1)?.to).toBe(NOW);
    expect(bars[0]?.what).toBe("scan");
  });

  it("leave out what never ran or ended before the day, and cut what began before it", () => {
    const bars = lanes(
      [
        job({ id: 1, state: "queued", started: null, ended: null }),
        job({ id: 2, state: "finished", started: at(30), ended: at(26) }),
        job({ id: 3, state: "finished", started: at(30), ended: at(20) }),
        job({ id: 4, state: "interrupted", started: at(2), ended: null, updated: at(1) }),
      ],
      SINCE,
      NOW,
    );
    expect(bars.map((bar) => [bar.job, bar.from === SINCE, bar.to])).toEqual([
      [3, true, Date.parse(at(20))],
      [4, false, Date.parse(at(1))],
    ]);
  });

  it("take a job that is in both lists once", () => {
    const running = job({ id: 7 });
    expect(together([running, job({ id: 8 })], [running]).map((one) => one.id)).toEqual([7, 8]);
  });
});
