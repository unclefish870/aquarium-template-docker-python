// The counted series of /metrics (LOG-13) as the metrics view shows them: the Core Web Vitals the browsers measured,
// summed over their ratings, and the requests and SQLite waits as rows. Every series counts since the program
// database began; a restore brings the counts of the backup.
import type { MetricList } from "../api/generated";

export type Series = MetricList["series"][number];

/** The web vitals in the order the view shows them; `CLS` is a score, the others milliseconds. */
export const VITALS = ["LCP", "INP", "CLS", "FCP", "TTFB"] as const;
export type Vital = (typeof VITALS)[number];
export const RATINGS = ["good", "needs-improvement", "poor"] as const;
export type Rating = (typeof RATINGS)[number];

/** One web vital over all its ratings. */
export interface VitalSummary {
  name: Vital;
  count: number;
  average: number;
  largest: number;
  /** How many measurements had each rating. */
  ratings: Record<Rating, number>;
}

/** The web vitals that were measured, each summed over its ratings, in the order of VITALS. */
export function vitals(series: readonly Series[]): VitalSummary[] {
  return VITALS.flatMap((name) => {
    const found = series.filter((s) => s.name === "web_vital" && s.labels.name === name);
    const count = found.reduce((sum, s) => sum + s.count, 0);
    if (count === 0) {
      return [];
    }
    const ratings = Object.fromEntries(
      RATINGS.map((rating) => [
        rating,
        found.filter((s) => s.labels.rating === rating).reduce((sum, s) => sum + s.count, 0),
      ]),
    ) as Record<Rating, number>;
    const total = found.reduce((sum, s) => sum + s.total, 0);
    const largest = Math.max(...found.map((s) => s.largest));
    return [{ name, count, average: total / count, largest, ratings }];
  });
}

/** The series of one name, the most measured first. */
export function rows(series: readonly Series[], name: Series["name"]): Series[] {
  return series.filter((s) => s.name === name).sort((a, b) => b.count - a.count);
}

/** The average of a series in milliseconds. */
export function average(series: Series): number {
  return series.count === 0 ? 0 : series.total / series.count;
}
