// The tokens of ui.json for the charts (block charts, UI-11): ECharts draws into a canvas, which no stylesheet
// reaches, so the colours and fonts come from the custom properties of the page (src/styles/_properties.scss) and are
// read again when the theme changes, on <html> or on the device. Series take the palette's colours in order. The
// base of every chart: aria with its description and decal patterns on (UI-14), tooltips drawn into the canvas
// instead of HTML with inline styles (SEC-08), and no animation with reduced motion.
import { useMutationObserver, usePreferredDark, usePreferredReducedMotion } from "@vueuse/core";
import type { EChartsOption } from "echarts";
import { type ComputedRef, computed, ref } from "vue";
import { PALETTE_SIZE } from "../components/tone";

/** The tokens a chart uses. */
export interface ChartTokens {
  text: string;
  muted: string;
  surface: string;
  border: string;
  control: string;
  accent: string;
  ok: string;
  error: string;
  focus: string;
  font: string;
  /** The palette of ui.json: the colours of series that name none of their own, in order. */
  palette: readonly string[];
}

const NAMES: Readonly<Record<Exclude<keyof ChartTokens, "palette">, string>> = {
  text: "--color-text",
  muted: "--color-muted",
  surface: "--color-surface",
  border: "--color-border",
  control: "--color-control",
  accent: "--color-accent",
  ok: "--color-ok",
  error: "--color-error",
  focus: "--color-focus",
  font: "--font",
};

/** The tokens as the page shows them now. */
export function readTokens(root: HTMLElement = document.documentElement): ChartTokens {
  const style = getComputedStyle(root);
  const entries = Object.entries(NAMES).map(([key, name]) => [
    key,
    style.getPropertyValue(name).trim(),
  ]);
  const palette = Array.from({ length: PALETTE_SIZE }, (_, index) =>
    style.getPropertyValue(`--color-palette-${index + 1}`).trim(),
  );
  return { ...Object.fromEntries(entries), palette } as unknown as ChartTokens;
}

/** The tokens, read again whenever the theme of the page or of the device changes. */
export function useChartTokens(): ComputedRef<ChartTokens> {
  const changes = ref(0);
  const dark = usePreferredDark();
  useMutationObserver(
    document.documentElement,
    () => {
      changes.value += 1;
    },
    { attributes: true, attributeFilter: ["data-bs-theme"] },
  );
  return computed(() => {
    void changes.value;
    void dark.value;
    return readTokens();
  });
}

/** The part of every chart's option that comes from the tokens and the rules of the block. */
export function baseOption(tokens: ChartTokens, still: boolean): EChartsOption {
  const axis = {
    axisLine: { lineStyle: { color: tokens.control } },
    axisTick: { lineStyle: { color: tokens.control } },
    axisLabel: { color: tokens.muted },
    splitLine: { lineStyle: { color: tokens.border } },
    nameTextStyle: { color: tokens.muted },
  };
  return {
    aria: { enabled: true, decal: { show: true } },
    animation: !still,
    backgroundColor: "transparent",
    color: [...tokens.palette],
    textStyle: { color: tokens.text, fontFamily: tokens.font },
    legend: { textStyle: { color: tokens.text }, inactiveColor: tokens.border },
    tooltip: {
      renderMode: "richText",
      backgroundColor: tokens.surface,
      borderColor: tokens.border,
      textStyle: { color: tokens.text, fontFamily: tokens.font },
    },
    xAxis: axis,
    yAxis: axis,
  };
}

/** Whether charts stay still: the device asks for reduced motion. */
export function useStill(): ComputedRef<boolean> {
  const motion = usePreferredReducedMotion();
  return computed(() => motion.value === "reduce");
}
