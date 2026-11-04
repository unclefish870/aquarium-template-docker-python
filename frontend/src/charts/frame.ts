// What ChartFrame.vue shows beside its chart (block charts): the data as a table (UI-14).
import type { RouteLocationRaw } from "vue-router";

/** A cell of the table: text, or a link into the app for what the row stands for. */
export interface Cell {
  text: string;
  to?: RouteLocationRaw;
}

/** The tooltip's text for the points under the pointer, one line each, after the time. */
export function tooltipText(
  heading: (at: number) => string,
  value: (series: string, value: number) => string,
): (params: unknown) => string {
  return (params) => {
    const items = (Array.isArray(params) ? params : [params]) as {
      axisValue?: number | string;
      seriesName?: string;
      seriesId?: string;
      value?: number | null | [number, number | null];
    }[];
    const first = items[0];
    if (first === undefined) {
      return "";
    }
    const lines = items.flatMap((item) => {
      const shown = Array.isArray(item.value) ? item.value[1] : item.value;
      return shown === null || shown === undefined
        ? []
        : [`${item.seriesName ?? ""}: ${value(item.seriesId ?? "", shown)}`];
    });
    const at = Array.isArray(first.value) ? first.value[0] : Number(first.axisValue);
    return [heading(at), ...lines].join("\n");
  };
}
