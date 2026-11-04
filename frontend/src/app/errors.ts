// Errors of the app that no view caught (LOG-05): Vue's error handler, the page's uncaught errors and promises
// rejected without a handler go to the server's log, which gives each an error ID; the frame shows the ID, so that
// what the user saw leads to the full record. A call the server refused is not one of them: the server logged it
// already. The same error goes once per page, and at most PER_PAGE errors go at all, so that a broken view in a loop
// cannot flood the log; what one moment brought goes together in one call. A lost report is dropped.
import { type App, shallowRef } from "vue";
import { type ErrorsInput, errors } from "../api/generated";
import { ApiError } from "../api/http";

type Reported = ErrorsInput["errors"][number];
export type Kind = Reported["kind"];

/** The most errors in one call, as the server takes them; more wait for the next. */
export const PER_CALL = 5;
/** The most errors one page reports; the rest stay in the browser's console. */
export const PER_PAGE = 20;
// The longest message, stack trace and path the server takes.
const MESSAGE = 500;
const STACK = 4000;
const PAGE = 200;
/** Milliseconds the errors of one moment wait for each other before they go. */
export const GATHER = 1_000;

/** The error ID of the last error the server logged, for the frame to show; `null` until there is one. */
export const lastErrorId = shallowRef<string | null>(null);

const seen = new Set<string>();
let waiting: Reported[] = [];
let timer: ReturnType<typeof setTimeout> | undefined;

/** An error as the server takes it; `null` for one that is no error of the interface. */
export function reportedError(
  kind: Kind,
  error: unknown,
  page: string = window.location.pathname,
): Reported | null {
  if (error instanceof ApiError || (error instanceof DOMException && error.name === "AbortError")) {
    return null;
  }
  const message = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  const stack = error instanceof Error ? (error.stack ?? "") : "";
  return {
    kind,
    message: message.slice(0, MESSAGE),
    stack: stack.slice(0, STACK),
    page: page.slice(0, PAGE),
  };
}

/** Keeps an error for the next report, unless the page reported it or PER_PAGE errors already. */
export function caught(kind: Kind, error: unknown): void {
  const reported = reportedError(kind, error);
  if (reported === null) {
    return;
  }
  const key = `${reported.kind}\n${reported.message}\n${reported.stack.split("\n", 2)[1] ?? ""}`;
  if (seen.has(key) || seen.size >= PER_PAGE) {
    return;
  }
  seen.add(key);
  waiting.push(reported);
  if (document.visibilityState === "hidden") {
    report();
  } else {
    timer ??= setTimeout(report, GATHER);
  }
}

/** Sends what waits, in calls of at most PER_CALL errors; the last ID the server gives becomes `lastErrorId`. */
export function report(): void {
  clearTimeout(timer);
  timer = undefined;
  const keepalive = document.visibilityState === "hidden";
  while (waiting.length > 0) {
    errors({ errors: waiting.splice(0, PER_CALL) }, { keepalive })
      .then((logged) => {
        const last = logged.error_ids.findLast((id) => id !== null);
        if (last !== undefined && last !== null) {
          lastErrorId.value = last;
        }
      })
      .catch(() => undefined);
  }
}

/** Forgets what the page reported, for tests. */
export function forgetErrors(): void {
  clearTimeout(timer);
  timer = undefined;
  seen.clear();
  waiting = [];
  lastErrorId.value = null;
}

/** Reports the errors of the app and of the page; once, when the app starts. They still show in the console. */
export function startErrorReports(app: App): void {
  app.config.errorHandler = (error) => {
    console.error(error);
    caught("vue", error);
  };
  window.addEventListener("error", (event) => caught("error", event.error ?? event.message));
  window.addEventListener("unhandledrejection", (event) => caught("rejection", event.reason));
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden" && waiting.length > 0) {
      report();
    }
  });
}
