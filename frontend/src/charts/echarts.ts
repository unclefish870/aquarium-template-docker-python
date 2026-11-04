// Apache ECharts as the block charts uses it (STK-02, UI-14): only the chart types and components the charts need,
// so that the chunk stays small, and the canvas renderer, which sets its styles through the CSSOM that the CSP allows
// (SEC-08), where SVG would write style attributes. A legend that does not fit on one line, as on a narrow screen,
// pages instead of wrapping over the axes. Every chart goes through ChartFrame.vue.
import { BarChart, CustomChart, LineChart } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  LegendComponent,
  LegendScrollComponent,
  MarkAreaComponent,
  TooltipComponent,
} from "echarts/components";
import { use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

use([
  AriaComponent,
  BarChart,
  CanvasRenderer,
  CustomChart,
  GridComponent,
  LegendComponent,
  LegendScrollComponent,
  LineChart,
  MarkAreaComponent,
  TooltipComponent,
]);

export { default as VChart } from "vue-echarts";
