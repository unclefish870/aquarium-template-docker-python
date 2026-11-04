// Every test file: the API through MSW; an unanswered call fails the test.
import { afterAll, afterEach, beforeAll } from "vitest";
import { forgetAnswers } from "../src/api/http";
import { server } from "./server";

// The wall clock may step back: a virtual machine's clock (WSL, for one) that runs fast is set right from its host
// now and then. Vue drops an event stamped no later than the moment its handler was attached, and test-utils stamps
// each event with Date.now(): after a step back, clicks and input would vanish without a word. In the tests the
// clock only goes forward; fake timers still replace it where a test asks for them.
const origin = Date.now() - performance.now();
Date.now = () => Math.floor(origin + performance.now());

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => {
  server.resetHandlers();
  forgetAnswers();
});
afterAll(() => server.close());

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
