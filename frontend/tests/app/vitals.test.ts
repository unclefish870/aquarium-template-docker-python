// The Core Web Vitals (LOG-13): what the app reports of `web-vitals`, in calls the browser finishes past the page's
// end, and a value that comes once the page is hidden goes at once.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { measured, PER_CALL, report, reported } from "../../src/app/vitals";
import { server } from "../server";

function sent(): unknown[][] {
  const calls: unknown[][] = [];
  server.use(
    http.post("/api/v1/vitals", async ({ request }) => {
      calls.push(((await request.json()) as { vitals: unknown[] }).vitals);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return calls;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("the web vitals", () => {
  it("go as the server takes them, within its limits", () => {
    expect(reported({ name: "LCP", value: 1234.5, rating: "good" })).toEqual({
      name: "LCP",
      value: 1234.5,
      rating: "good",
    });
    expect(reported({ name: "TTFB", value: -3, rating: "good" }).value).toBe(0);
    expect(reported({ name: "INP", value: 9e9, rating: "poor" }).value).toBe(3_600_000);
  });

  it("wait for the report and go in calls of at most PER_CALL, kept alive", async () => {
    const calls = sent();
    const fetching = vi.spyOn(globalThis, "fetch");
    for (let index = 0; index < PER_CALL + 1; index++) {
      measured({ name: "CLS", value: 0.01, rating: "good" });
    }
    expect(calls).toEqual([]);
    report();
    await flushPromises();
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls.map((vitals) => vitals.length).sort()).toEqual([1, PER_CALL]);
    expect(fetching.mock.calls.every(([, init]) => init?.keepalive === true)).toBe(true);
    report();
    await flushPromises();
    expect(calls).toHaveLength(2); // nothing waits any more
  });

  it("go at once while the page is hidden", async () => {
    const calls = sent();
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    measured({ name: "INP", value: 80, rating: "good" });
    await vi.waitFor(() => expect(calls).toEqual([[{ name: "INP", value: 80, rating: "good" }]]));
  });

  it("are dropped when the server cannot take them", async () => {
    server.use(http.post("/api/v1/vitals", () => HttpResponse.json({}, { status: 500 })));
    measured({ name: "FCP", value: 300, rating: "good" });
    expect(() => report()).not.toThrow();
    await flushPromises();
  });
});
