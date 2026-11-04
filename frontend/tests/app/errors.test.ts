// Errors no view caught (LOG-05): what the app reports of them, once each and at most PER_PAGE per page, gathered into
// calls of at most PER_CALL, and the error ID the server gives back for the frame to show.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createApp, defineComponent, h } from "vue";
import { ApiError } from "../../src/api/http";
import {
  caught,
  forgetErrors,
  GATHER,
  lastErrorId,
  PER_CALL,
  PER_PAGE,
  report,
  reportedError,
  startErrorReports,
} from "../../src/app/errors";
import { server } from "../server";

interface Sent {
  kind: string;
  message: string;
  stack: string;
  page: string;
}

function sent(): Sent[][] {
  const calls: Sent[][] = [];
  let next = 1;
  server.use(
    http.post("/api/v1/errors", async ({ request }) => {
      const reported = ((await request.json()) as { errors: Sent[] }).errors;
      calls.push(reported);
      return HttpResponse.json({
        schema_version: 1,
        error_ids: reported.map(() => `E-${String(next++).padStart(4, "0")}`),
      });
    }),
  );
  return calls;
}

function failure(message: string): Error {
  const error = new TypeError(message);
  error.stack = `TypeError: ${message}\n    at view (/static/build/vue/app.js:1:${message.length})`;
  return error;
}

/** A view that fails as it starts. */
const Broken = defineComponent({
  setup() {
    throw failure("in setup");
  },
  render: () => h("p"),
});

beforeEach(() => {
  forgetErrors();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("an error no view caught", () => {
  it("goes as the server takes it, within its limits", () => {
    const reported = reportedError("vue", failure("x is undefined"), "/app/jobs");
    expect(reported).toEqual({
      kind: "vue",
      message: "TypeError: x is undefined",
      stack: "TypeError: x is undefined\n    at view (/static/build/vue/app.js:1:14)",
      page: "/app/jobs",
    });
    const long = reportedError("error", new Error("y".repeat(900), {}), `/${"p".repeat(300)}`);
    expect(long?.message).toHaveLength(500);
    expect(long?.page).toHaveLength(200);
    expect(reportedError("rejection", "just a text")).toMatchObject({
      message: "just a text",
      stack: "",
    });
  });

  it("is no error of the interface when the server refused a call or a call was cancelled", () => {
    expect(reportedError("rejection", new ApiError(409, null))).toBeNull();
    expect(reportedError("rejection", new DOMException("gone", "AbortError"))).toBeNull();
  });

  it("waits for the errors of the same moment, goes once, and its ID becomes the last one", async () => {
    vi.useFakeTimers();
    const calls = sent();
    caught("vue", failure("a"));
    caught("vue", failure("a"));
    caught("rejection", failure("b"));
    expect(calls).toEqual([]);
    await vi.advanceTimersByTimeAsync(GATHER);
    expect(calls).toHaveLength(1);
    expect(calls[0]?.map((error) => error.kind)).toEqual(["vue", "rejection"]);
    await vi.waitFor(() => expect(lastErrorId.value).toBe("E-0002"));
    caught("vue", failure("a"));
    await vi.advanceTimersByTimeAsync(GATHER);
    expect(calls).toHaveLength(1); // the page reported it already
  });

  it("goes in calls of at most PER_CALL, and no more than PER_PAGE per page", async () => {
    const calls = sent();
    for (let index = 0; index < PER_PAGE + 3; index++) {
      caught("error", failure(`error ${index}`));
    }
    report();
    await vi.waitFor(() => expect(calls).toHaveLength(Math.ceil(PER_PAGE / PER_CALL)));
    expect(calls.flat()).toHaveLength(PER_PAGE);
    expect(calls.every((errors) => errors.length <= PER_CALL)).toBe(true);
  });

  it("goes at once and kept alive while the page is hidden", async () => {
    const calls = sent();
    const fetching = vi.spyOn(globalThis, "fetch");
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    caught("error", failure("while leaving"));
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(fetching.mock.calls.every(([, init]) => init?.keepalive === true)).toBe(true);
  });

  it("is dropped when the server cannot take it, and an ID the server did not give changes nothing", async () => {
    let answered = 0;
    server.use(
      http.post("/api/v1/errors", () => {
        answered++;
        return HttpResponse.json({}, { status: 500 });
      }),
    );
    caught("error", failure("lost"));
    expect(() => report()).not.toThrow();
    await vi.waitFor(() => expect(answered).toBe(1));
    await flushPromises();
    expect(lastErrorId.value).toBeNull();
    server.use(
      http.post("/api/v1/errors", () => {
        answered++;
        return HttpResponse.json({ schema_version: 1, error_ids: [null] });
      }),
    );
    caught("error", failure("over the budget"));
    report();
    await vi.waitFor(() => expect(answered).toBe(2));
    await flushPromises();
    expect(lastErrorId.value).toBeNull();
  });

  it("of a component goes through Vue's error handler and still shows in the console", async () => {
    const calls = sent();
    const console = vi.spyOn(globalThis.console, "error").mockImplementation(() => undefined);
    const app = createApp(Broken);
    startErrorReports(app);
    app.mount(document.createElement("div"));
    report();
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]?.[0]).toMatchObject({
      kind: "vue",
      message: "TypeError: in setup",
    });
    expect(console).toHaveBeenCalled();
    app.unmount();
  });

  it("of the page and an unhandled rejection are reported too", async () => {
    const calls = sent();
    startErrorReports(createApp(Broken)); // not mounted: only the page's errors
    window.dispatchEvent(
      new ErrorEvent("error", {
        error: failure("on the page"),
        message: "on the page",
      }),
    );
    const rejection = new Event("unhandledrejection") as PromiseRejectionEvent;
    Object.defineProperty(rejection, "reason", {
      value: failure("not handled"),
    });
    window.dispatchEvent(rejection);
    report();
    await vi.waitFor(() =>
      expect(calls.flat().map((error) => error.kind)).toEqual(["error", "rejection"]),
    );
  });
});
