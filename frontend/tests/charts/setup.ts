// ECharts draws into a canvas, which jsdom does not have (block charts): the tests see a chart as the option it would
// get, and Playwright sees it drawn (UI-12). vite.config.ts loads this file for every test file.
import { vi } from "vitest";

vi.mock("../../src/charts/echarts", async () => {
  const { defineComponent, h } = await import("vue");
  const VChart = defineComponent({
    name: "VChart",
    props: {
      option: { type: Object, required: true },
      group: { type: String, default: undefined },
      initOptions: { type: Object, default: undefined },
      autoresize: Boolean,
    },
    emits: ["click"],
    setup: () => () => h("div", { class: "chart-stub" }),
  });
  return { VChart };
});
