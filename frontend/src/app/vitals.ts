// The Core Web Vitals of the app (LOG-13): `web-vitals` measures them in the browser, and the server counts them
// for /metrics and the metrics page. A metric is reported once it is final, mostly when the page hides; the values
// wait until then and go together in one call, which the browser finishes even when the page closes. A lost report
// costs only a measurement, so a failed call is dropped.
import { type Metric, onCLS, onFCP, onINP, onLCP, onTTFB } from "web-vitals";
import { type VitalsInput, vitals } from "../api/generated";

type Vital = VitalsInput["vitals"][number];

/** The most values in one call, as the server takes them; more wait for the next. */
export const PER_CALL = 20;
/** The largest value the server counts: an hour in milliseconds. */
const LARGEST = 3_600_000;

const waiting: Vital[] = [];

/** A measured metric as the server takes it. */
export function reported(metric: Pick<Metric, "name" | "value" | "rating">): Vital {
  return {
    name: metric.name,
    value: Math.min(Math.max(metric.value, 0), LARGEST),
    rating: metric.rating,
  };
}

/** Keeps a measured metric for the next report; while the page is hidden, it goes at once. */
export function measured(metric: Pick<Metric, "name" | "value" | "rating">): void {
  waiting.push(reported(metric));
  if (document.visibilityState === "hidden") {
    report();
  }
}

/** Sends what waits, in calls of at most PER_CALL values. */
export function report(): void {
  while (waiting.length > 0) {
    vitals({ vitals: waiting.splice(0, PER_CALL) }, { keepalive: true }).catch(() => undefined);
  }
}

/** Measures the page and reports when it hides; once, when the app starts. */
export function startVitals(): void {
  for (const measure of [onCLS, onFCP, onINP, onLCP, onTTFB]) {
    measure(measured);
  }
  // `web-vitals` finishes its values on the same event, before or after this listener; `measured` sends those after.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      report();
    }
  });
}
