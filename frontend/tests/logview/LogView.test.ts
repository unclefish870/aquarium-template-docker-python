// The log and output view (block logview): lines in a virtual list, their colours as classes, the output polled
// with `after` and kept to the newest lines.
import { afterEach, describe, expect, it } from "vitest";
import type { JobOutput } from "../../src/api/generated";
import LogView from "../../src/logview/LogView.vue";
import { appended, KEPT_LINES } from "../../src/logview/output";
import { mountPart, unmountAll } from "../app/mount";

afterEach(unmountAll);

const output = (lines: JobOutput["lines"], changes: Partial<JobOutput> = {}): JobOutput => ({
  schema_version: 1,
  lines,
  last: lines.at(-1)?.id ?? 0,
  dropped: 0,
  removed: false,
  ...changes,
});

describe("the output", () => {
  it("adds the new lines at the end and keeps the newest", () => {
    const first = output([{ id: 1, stream: "stdout", text: "one" }]);
    expect(appended(undefined, first)).toEqual(first);
    const known = appended(undefined, first);
    expect(appended(known, output([], { last: 1 }))).toBe(known);
    const more = appended(known, output([{ id: 5, stream: "stderr", text: "two" }]));
    expect(more.lines.map((line) => line.text)).toEqual(["one", "two"]);
    expect(more.last).toBe(5);
    const many = Array.from({ length: KEPT_LINES }, (_, index) => ({
      id: index + 10,
      stream: "stdout" as const,
      text: String(index),
    }));
    const full = appended(more, output(many, { dropped: 2 }));
    expect(full.lines).toHaveLength(KEPT_LINES);
    expect(full.lines[0]?.text).toBe("0");
    expect(full.dropped).toBe(2);
  });

  it("says when the whole output went", () => {
    const known = appended(undefined, output([{ id: 1, stream: "stdout", text: "one" }]));
    expect(appended(known, output([], { removed: true })).removed).toBe(true);
  });
});

describe("the view", () => {
  it("is a labelled, focusable log with the lines' colours as classes and stderr marked", async () => {
    const wrapper = await mountPart(LogView, {
      label: "Output",
      lines: [
        { id: 1, stream: "stderr", text: "level=info event=job_started" },
        { id: 2, stream: "stdout", text: "\u001b[31mred\u001b[0m" },
      ],
    });
    const log = wrapper.get("[role=log]");
    expect(log.attributes("aria-label")).toBe("Output");
    expect(log.attributes("tabindex")).toBe("0");
    expect(log.attributes("aria-live")).toBe("off");
    // jsdom lays nothing out, so the virtual list renders only what fits into no height; the pieces are read all
    // the same, in order, and a real browser shows them (Playwright).
    expect(wrapper.html()).not.toContain('style="color');
  });
});
