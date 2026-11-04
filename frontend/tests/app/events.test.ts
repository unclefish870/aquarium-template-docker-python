// The events of the app: newest first, new ones in front, the same object when nothing came.
import { describe, expect, it } from "vitest";
import { added, countLevels, KEPT, levelTone, type StoredEvent } from "../../src/app/events";
import { EVENTS } from "../server";

describe("the event log", () => {
  it("turns the API's events into entries, newest first", () => {
    const log = added(undefined, EVENTS);
    expect(log.last).toBe(3);
    expect(log.entries.map((entry) => entry.id)).toEqual([3, 2, 1]);
    expect(log.entries[1]?.details).toEqual(["reason=host", "path=/status"]);
    expect(log.entries[0]?.at.toISOString()).toBe("2026-10-23T10:02:00.000Z");
  });

  it("stays the same object when nothing came, so that polling slows down", () => {
    const log = added(undefined, EVENTS);
    expect(added(log, { schema_version: 1, events: [], last: 3 })).toBe(log);
  });

  it("keeps at most the newest", () => {
    const [first] = EVENTS.events as [StoredEvent];
    let log = added(undefined, EVENTS);
    for (let id = 4; id < KEPT + 10; id++) {
      log = added(log, { schema_version: 1, events: [{ ...first, id }], last: id });
    }
    expect(log.entries).toHaveLength(KEPT);
    expect(log.entries[0]?.id).toBe(KEPT + 9);
  });

  it("counts the levels in the order they first appear", () => {
    expect([...countLevels(added(undefined, EVENTS).entries)]).toEqual([
      ["error", 1],
      ["warning", 2],
    ]);
  });

  it("colours errors red, warnings yellow and the rest muted", () => {
    expect(["critical", "error", "warning", "info"].map(levelTone)).toEqual([
      "danger",
      "danger",
      "warning",
      "secondary",
    ]);
  });
});
