// When a schedule runs, in words and as selection fields (DAT-16). The server reads every stored cron string into a
// timing once (`timing`), which the views show and put into the fields; the fields write the cron string back, so
// that a schedule made in the browser is stored as the CLI would store it. What the fields cannot say stays a cron
// string of its own (`custom`). The command line completes from the catalog (`commandCompletion`).
import type { CompletionContext, CompletionResult } from "@codemirror/autocomplete";
import { type CommandInfo, commands, type ScheduleList } from "../api/generated";

export type Schedule = ScheduleList["schedules"][number];
export type Timing = Schedule["timing"];
export type Every = Timing["every"];

export const EVERY: readonly Every[] = ["minutes", "hours", "day", "week", "month", "custom"];
/** The steps that divide the hour and the day, the only ones the server takes for `every`. */
export const MINUTE_STEPS: readonly number[] = [1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30];
export const HOUR_STEPS: readonly number[] = [1, 2, 3, 4, 6, 8, 12];

type Translate = (key: string, params?: Record<string, string | number>) => string;

const two = (value: number | null | undefined) => String(value ?? 0).padStart(2, "0");

/** The cron string of the fields; for `custom` the one typed. */
export function cronOf(timing: Timing, custom = ""): string {
  const minute = timing.minute ?? 0;
  const hour = timing.hour ?? 0;
  switch (timing.every) {
    case "minutes":
      return timing.count === 1 ? "* * * * *" : `*/${timing.count ?? 1} * * * *`;
    case "hours":
      return `${minute} ${timing.count === 1 ? "*" : `*/${timing.count ?? 1}`} * * *`;
    case "day":
      return `${minute} ${hour} * * *`;
    case "week":
      return `${minute} ${hour} * * ${timing.weekday ?? 0}`;
    case "month":
      return `${minute} ${hour} ${timing.day ?? 1} * *`;
    default:
      return custom.trim();
  }
}

/** When it runs, in words, as `dir schedule` says it in a terminal. */
export function timingText(t: Translate, timing: Timing, cron: string): string {
  const one = (timing.every === "minutes" || timing.every === "hours") && timing.count === 1;
  const key = one ? timing.every.slice(0, -1) : timing.every;
  return t(`schedules.timing.${key}`, {
    count: timing.count ?? 0,
    minute: timing.minute ?? 0,
    time: `${two(timing.hour)}:${two(timing.minute)}`,
    weekday: timing.weekday === null ? "" : t(`schedules.weekday.${timing.weekday}`),
    day: timing.day ?? 0,
    cron,
  });
}

/** The fields of a new schedule: daily at 03:00. */
export function newTiming(): Timing {
  return { every: "day", count: null, minute: 0, hour: 3, weekday: null, day: null };
}

/** The commands a schedule may run. */
const SCHEDULABLE: readonly CommandInfo[] = Object.values(
  commands as Record<string, CommandInfo>,
).filter((info) => info.schedulable);

/**
 * What a schedule's command line may go on with, from a catalog: first a command a schedule may run, then its options
 * not given yet, after an option with choices one of them. The server still checks the whole line.
 */
export function completionFrom(catalog: readonly CommandInfo[]) {
  // The longest names first, so that `del backup` wins over a `del`.
  const longestFirst = [...catalog].sort((a, b) => b.command.length - a.command.length);
  return (context: CompletionContext): CompletionResult | null => {
    const word = context.matchBefore(/[\w-]*/);
    if (word === null || (word.from === word.to && !context.explicit)) {
      return null;
    }
    const line = context.state.sliceDoc(0, word.from);
    const command = longestFirst.find((info) => `${line.trim()} `.startsWith(`${info.command} `));
    if (command === undefined) {
      const start = line.length - line.trimStart().length;
      return {
        from: start,
        options: longestFirst.map((info) => ({ label: info.command, type: "keyword" })),
      };
    }
    const given = line.trim().split(/\s+/);
    const option = command.options.find((one) => one.name === given.at(-1));
    if (option !== undefined && option.choices.length > 0) {
      return {
        from: word.from,
        options: option.choices.map((choice) => ({ label: choice, type: "enum" })),
      };
    }
    const unused = command.options.filter((one) => !given.includes(one.name));
    return {
      from: word.from,
      options: unused.map((one) => ({ label: one.name, type: "property" })),
    };
  };
}

/** The completion of a schedule's command line from the program's catalog. */
export const commandCompletion = completionFrom(SCHEDULABLE);
