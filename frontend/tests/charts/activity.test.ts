// The last day for the status page's charts (block charts, UI-13): gaps stay gaps, the emergency mode becomes
// bands, the table sums up quarters of an hour, and the polled samples keep one day.
import { describe, expect, it } from "vitest";
import type { ActivityList } from "../../src/api/generated";
import { added, line, minuteOf, quarters, type Sample, stages } from "../../src/charts/activity";

const at = (minute: number) =>
  new Date(Date.UTC(2026, 9, 29, 12, minute)).toISOString().replace(".000Z", "+00:00");

function sample(minute: number, changes: Partial<Sample> = {}): Sample {
  return {
    at: at(minute),
    memory_used: 500,
    memory_limit: 1000,
    memory_pressure: 1,
    stage: 0,
    jobs_running: 1,
    jobs_waiting: 0,
    requests: 3,
    ...changes,
  };
}

describe("the last day", () => {
  it("draws a missing minute as a gap, not as a line across it", () => {
    const minutes = [sample(0), sample(1), sample(4)].map(minuteOf);
    const points = line(minutes, (minute) => minute.memory);
    expect(points.map(([, value]) => value)).toEqual([50, 50, null, 50]);
    expect(points[2]?.[0]).toBe(Date.parse(at(2)));
  });

  it("reads the share of the limit, and nothing when it is unknown", () => {
    expect(minuteOf(sample(0, { memory_used: null })).memory).toBeNull();
    expect(minuteOf(sample(0, { memory_limit: null })).memory).toBeNull();
  });

  it("joins the minutes of the emergency mode into bands with their highest stage", () => {
    const minutes = [
      sample(0),
      sample(1, { stage: 1 }),
      sample(2, { stage: 2 }),
      sample(3),
      sample(5, { stage: 1 }),
    ].map(minuteOf);
    expect(stages(minutes)).toEqual([
      { from: Date.parse(at(1)), to: Date.parse(at(3)), stage: 2 },
      { from: Date.parse(at(5)), to: Date.parse(at(6)), stage: 1 },
    ]);
  });

  it("sums up quarters of an hour for the table", () => {
    const minutes = [
      sample(0, { jobs_running: 2, requests: null }),
      sample(14, { memory_used: 900, stage: 1 }),
      sample(15),
    ].map(minuteOf);
    const [first, second] = quarters(minutes);
    expect(first).toMatchObject({ memory: 90, stage: 1, running: 2, requests: 3 });
    expect(second?.from).toBe(Date.parse(at(15)));
  });

  it("adds polled samples at the end and keeps one day", () => {
    const list = (samples: Sample[]): ActivityList => ({
      schema_version: 1,
      samples,
      last: samples.at(-1)?.at ?? null,
    });
    const known = added(undefined, list([sample(0)]));
    expect(added(known, list([]))).toBe(known);
    const later = sample(0, { at: "2026-10-30T12:30:00+00:00" });
    expect(added(known, list([later])).samples).toEqual([later]);
  });
});
