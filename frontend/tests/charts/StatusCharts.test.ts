// The status page's charts (block charts, UI-13, UI-14): what each chart gets drawn, aria and decal on, tooltips in
// the canvas, the data as a table, and a bar or its table cell leading to the jobs of that hour.
import { flushPromises } from "@vue/test-utils";
import type { EChartsOption } from "echarts";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mountApp, unmountAll } from "../app/mount";
import { ACTIVITY, answers, STATUS, server } from "../server";

afterEach(unmountAll);

async function charts() {
  const mounted = await mountApp("/");
  await vi.dynamicImportSettled(); // the charts come in a chunk of their own
  await flushPromises();
  await flushPromises();
  const frames = mounted.wrapper.findAllComponents({ name: "VChart" });
  const options = frames.map((frame) => frame.props("option") as EChartsOption);
  return { ...mounted, frames, options };
}

const ids = (option: EChartsOption | undefined) =>
  (option?.series as { id: string }[] | undefined)?.map((series) => series.id);

describe("the charts of the status page", () => {
  it("draw memory, load and the ended jobs, each accessible and on the tokens", async () => {
    const { options } = await charts();
    expect(options.map(ids)).toEqual([
      ["memory", "pressure"],
      ["running", "waiting", "requests"],
      ["finished", "failed", "stopped"],
    ]);
    for (const option of options) {
      expect(option.aria).toEqual({ enabled: true, decal: { show: true } });
      expect((option.tooltip as { renderMode: string }).renderMode).toBe("richText");
      expect(option.legend).toMatchObject({ show: true, top: 0 }); // several series
    }
    const memory = (options[0]?.series as { markArea: { data: unknown[] } }[])[0];
    expect(memory?.markArea.data).toHaveLength(1); // the minute at stage 2
    const jobs = (options[2]?.series as { data: number[] }[]).map((series) => series.data.at(-1));
    expect(jobs).toEqual([3, 1, 0]);
  });

  it("keep the colour of the tokens on axis labels with a formatter of their own", async () => {
    const { options } = await charts();
    const [time, percent] = [options[0]?.xAxis, options[0]?.yAxis] as { axisLabel: object }[][];
    for (const axis of [time?.[0], percent?.[0]]) {
      expect(Object.keys(axis?.axisLabel ?? {})).toEqual(
        expect.arrayContaining(["color", "formatter"]),
      );
    }
  });

  it("show their data as a table on request", async () => {
    const { wrapper } = await charts();
    const button = wrapper
      .findAll("button")
      .find((found) => found.text() === "Show the data as a table");
    expect(button?.attributes("aria-expanded")).toBe("false");
    await button?.trigger("click");
    expect(button?.attributes("aria-expanded")).toBe("true");
    const table = wrapper.get(`#${button?.attributes("aria-controls")}`);
    expect(table.isVisible()).toBe(true);
    expect(table.findAll("tbody tr")).toHaveLength(1); // one quarter of an hour
  });

  it("lead from a bar, or its table cell, to the jobs of that hour and outcome", async () => {
    const { frames, router, wrapper } = await charts();
    frames[2]?.vm.$emit("click", { seriesId: "failed", dataIndex: 23 });
    await flushPromises();
    expect(router.currentRoute.value.name).toBe("jobs");
    expect(router.currentRoute.value.query).toEqual({
      state: "failed",
      ended_after: STATUS.last_day.jobs[23]?.hour,
      ended_before: new Date(
        Date.parse(STATUS.last_day.jobs[23]?.hour ?? "") + 3_600_000,
      ).toISOString(),
    });
    expect(wrapper.text()).toContain("Jobs that ended between");
  });

  it("say so while nothing was measured", async () => {
    server.use(answers.activity({ ...ACTIVITY, samples: [], last: null }));
    const { wrapper, options } = await charts();
    expect(wrapper.text()).toContain("No measurements yet");
    expect(options.map(ids)).toEqual([["finished", "failed", "stopped"]]);
  });
});
