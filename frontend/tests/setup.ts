// Every test file: the API through MSW; an unanswered call fails the test.
import { afterAll, afterEach, beforeAll } from "vitest";
import { forgetAnswers } from "../src/api/http";
import { server } from "./server";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => {
  server.resetHandlers();
  forgetAnswers();
});
afterAll(() => server.close());
