// When a schedule runs (DAT-16): the choices of the fields, the cron string they write, and the words for it.
import { describe, expect, it } from "vitest";
import {
  cronOf,
  EVERY,
  HOUR_STEPS,
  MINUTE_STEPS,
  newTiming,
  type Timing,
  timingText,
} from "../../src/app/schedules";

const timing = (changes: Partial<Timing>): Timing => ({ ...newTiming(), ...changes });

/** The key and the values a text would get. */
const asked = (key: string, params?: Record<string, string | number>) =>
  `${key} ${JSON.stringify(params ?? {})}`;

describe("the fields of a schedule", () => {
  it("offer every kind and only the steps that divide the hour and the day", () => {
    expect(EVERY).toEqual(["minutes", "hours", "day", "week", "month", "custom"]);
    expect(MINUTE_STEPS).toEqual([1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30]);
    expect(HOUR_STEPS).toEqual([1, 2, 3, 4, 6, 8, 12]);
  });

  it("start daily at 03:00", () => {
    expect(newTiming()).toEqual({
      every: "day",
      count: null,
      minute: 0,
      hour: 3,
      weekday: null,
      day: null,
    });
  });

  it("write the cron string of each kind", () => {
    expect(cronOf(timing({ every: "minutes", count: 1 }))).toBe("* * * * *");
    expect(cronOf(timing({ every: "minutes", count: null }))).toBe("*/1 * * * *");
    expect(cronOf(timing({ every: "hours", count: 2, minute: 5 }))).toBe("5 */2 * * *");
    expect(cronOf(timing({ every: "hours", count: null, minute: 5 }))).toBe("5 */1 * * *");
    expect(cronOf(timing({ every: "day", minute: 30, hour: 4 }))).toBe("30 4 * * *");
    expect(cronOf(timing({ every: "day", minute: null, hour: null }))).toBe("0 0 * * *");
    expect(cronOf(timing({ every: "week", weekday: null }))).toBe("0 3 * * 0");
    expect(cronOf(timing({ every: "month", day: null }))).toBe("0 3 1 * *");
    expect(cronOf(timing({ every: "custom" }), "  0 1 * * 1-5 ")).toBe("0 1 * * 1-5");
    expect(cronOf(timing({ every: "custom" }))).toBe("");
  });

  it("say it in words, one minute or hour by its own text", () => {
    const words = (changes: Partial<Timing>) => timingText(asked, timing(changes), "c");
    expect(words({ every: "minutes", count: 1 })).toMatch(/^schedules\.timing\.minute /);
    expect(words({ every: "hours", count: 1 })).toMatch(/^schedules\.timing\.hour /);
    expect(words({ every: "hours", count: 2 })).toMatch(/^schedules\.timing\.hours /);
    expect(words({ every: "day", count: 1 })).toMatch(/^schedules\.timing\.day /);
    expect(words({ every: "week", weekday: 2, hour: 7, minute: 5 })).toBe(
      `schedules.timing.week ${JSON.stringify({
        count: 0,
        minute: 5,
        time: "07:05",
        weekday: "schedules.weekday.2 {}",
        day: 0,
        cron: "c",
      })}`,
    );
    expect(words({ every: "day", minute: null, hour: null })).toContain('"minute":0');
    expect(words({ every: "day" })).toContain('"weekday":""');
    expect(words({ every: "month", day: 15 })).toContain('"day":15');
  });
});
