// Every test file: the API through MSW; an unanswered call fails the test. So does a warning or an error on the
// console.
import { afterAll, afterEach, beforeAll, beforeEach, expect, vi } from "vitest";
import { forgetAnswers } from "../src/api/http";
import { server } from "./server";

// The wall clock may step back: a virtual machine's clock (WSL, for one) that runs fast is set right from its host
// now and then. Vue drops an event stamped no later than the moment its handler was attached, and test-utils stamps
// each event with Date.now(): after a step back, clicks and input would vanish without a word. In the tests the
// clock only goes forward; fake timers still replace it where a test asks for them.
const origin = Date.now() - performance.now();
Date.now = () => Math.floor(origin + performance.now());

// A call a test started belongs to that test, also one that comes after its last line: a click whose answer reads
// the lists again, for one. Before the handlers go back, the calls are waited for until none is under way and two
// looks a poll apart saw no new one, so that none meets the handlers of the next test. A test that holds an answer
// back gives it before it ends; one that does not fails here, and its calls are forgotten for the next test. Under
// load (the gates build and test several copies at once) one call can take longer than a second: the wait is
// `QUIET_MS`, which only a test whose call hangs ever waits out.
const QUIET_MS = 5_000;
const underway = new Set<string>();
let started = 0;
server.events.on("request:start", ({ requestId, request }) => {
  if (request.signal.aborted) {
    return;
  }
  underway.add(requestId);
  started += 1;
  // MSW emits no `request:end` when the caller aborts an in-flight fetch (for example when a view
  // unmounts or a newer refetch replaces it), so clear it from `underway` on abort as well.
  request.signal.addEventListener("abort", () => underway.delete(requestId), { once: true });
});
server.events.on("request:end", ({ requestId }) => {
  underway.delete(requestId);
});
server.events.on("unhandledException", ({ requestId }) => {
  underway.delete(requestId);
});

async function quiet(): Promise<void> {
  let seen = -1;
  try {
    await vi.waitFor(() => {
      const now = started;
      if (underway.size > 0 || now !== seen) {
        seen = now;
        throw new Error(`calls of the test are still under way: ${underway.size}`);
      }
    }, QUIET_MS);
  } finally {
    underway.clear();
  }
}

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(async () => {
  try {
    await quiet();
  } finally {
    server.resetHandlers();
    forgetAnswers();
  }
});
afterAll(() => server.close());

// Nothing reaches the console unnoticed: what Vue, the router or jsdom warn about fails the test that caused it. A
// test that expects a message replaces the function itself (vi.spyOn) and checks what it got.
const said: string[] = [];
beforeEach(() => {
  for (const level of ["warn", "error"] as const) {
    vi.spyOn(console, level).mockImplementation((...parts: unknown[]) => {
      said.push(parts.map(String).join(" "));
    });
  }
});
afterEach(() => {
  expect(said.splice(0)).toEqual([]);
});

// CodeMirror (editor, diff, code settings) measures text through ranges, which jsdom does not lay out. The build
// tests run in Node, without a DOM.
beforeAll(() => {
  if (typeof Range === "undefined") {
    return;
  }
  const none = () => ({ length: 0, item: () => null, [Symbol.iterator]: [][Symbol.iterator] });
  Range.prototype.getClientRects = none as unknown as Range["getClientRects"];
  Range.prototype.getBoundingClientRect = () => new DOMRect();
});
