// The tooltip of a chart (UI-14): the time first, then one line for each point under the pointer that has a value,
// whatever shape ECharts hands its points in.
import { describe, expect, it, vi } from "vitest";
import { tooltipText } from "../../src/charts/frame";

const heading = (at: number) => `at ${at}`;
const value = (series: string, shown: number) => `${shown} (${series})`;

describe("tooltipText", () => {
  it("writes the time and a line for each point, from the points of an axis", () => {
    const text = tooltipText(
      heading,
      value,
    )([
      { axisValue: "1700", seriesName: "Jobs", seriesId: "jobs", value: 3 },
      { axisValue: "1700", seriesName: "Failed", seriesId: "failed", value: 0 },
    ]);
    expect(text).toBe("at 1700\nJobs: 3 (jobs)\nFailed: 0 (failed)");
  });

  it("takes a single point too, and the time from a point given as time and value", () => {
    const text = tooltipText(
      heading,
      value,
    )({ seriesName: "CPU", seriesId: "cpu", value: [42, 7] });
    expect(text).toBe("at 42\nCPU: 7 (cpu)");
  });

  it("leaves out a point without a value, and names an unnamed series with nothing", () => {
    const named = vi.fn(value);
    const text = tooltipText(
      heading,
      named,
    )([
      { axisValue: 5, seriesName: "Gap", seriesId: "gap", value: null },
      { axisValue: 5, seriesName: "Pair gap", value: [5, null] },
      { axisValue: 5, seriesName: "Missing" },
      { axisValue: 5, value: 1 },
    ]);
    expect(text).toBe("at 5\n: 1 ()");
    expect(named).toHaveBeenCalledOnce();
    expect(named).toHaveBeenCalledWith("", 1);
  });

  it("is empty without any point", () => {
    expect(tooltipText(heading, value)([])).toBe("");
  });
});
