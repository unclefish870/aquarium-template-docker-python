// The events of the event table (LOG-09) through GET /api/v1/events, polled (UI-02): the first call gets the
// newest, every later one only those after the last it knows, which the query adds in front.
import { useQuery, useQueryCache } from "@pinia/colada";
import { events, keys, type PolledEvents } from "../api/generated";
import type { Tone } from "../components/tone";
import { usePolling } from "./polling";

/** One event as the views show it: newest first, the fields as `name=value`. */
export interface EventEntry {
  id: number;
  at: Date;
  level: string;
  event: string;
  error_id: string | null;
  details: string[];
}

/** The events the app knows, newest first, and the last ID, the `after` of the next call. */
export interface EventLog {
  entries: readonly EventEntry[];
  last: number;
}

/** How many events the app keeps; the oldest go. */
export const KEPT = 500;

/** An event as the API delivers it. */
export type StoredEvent = PolledEvents["events"][number];

/** An event as the views show it. */
function shown(entry: StoredEvent): EventEntry {
  return {
    id: entry.id,
    at: new Date(entry.at),
    level: entry.level,
    event: entry.event,
    error_id: entry.error_id,
    details: Object.entries(entry.fields).map(([name, value]) => `${name}=${String(value)}`),
  };
}

/** The known events with the new ones in front; the same object when there is nothing new. */
export function added(known: EventLog | undefined, answer: PolledEvents): EventLog {
  if (known !== undefined && answer.events.length === 0) {
    return known;
  }
  const fresh = answer.events.map(shown).reverse();
  return { entries: [...fresh, ...(known?.entries ?? [])].slice(0, KEPT), last: answer.last };
}

/** Counts the events per level, in the order the levels first appear. */
export function countLevels(entries: readonly EventEntry[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const entry of entries) {
    counts.set(entry.level, (counts.get(entry.level) ?? 0) + 1);
  }
  return counts;
}

/** The colour of a level's badge: errors red, warnings yellow, the rest muted; the badge says the level in words. */
export function levelTone(level: string): Tone {
  if (level === "error" || level === "critical") {
    return "danger";
  }
  return level === "warning" ? "warning" : "secondary";
}

/** The events, polled while the calling view is open. Administrators only, as the API. */
export function useEvents() {
  const cache = useQueryCache();
  const key = keys.events();
  const query = useQuery({
    key,
    // Live data: every view asks anew. Colada also cancels the call of a view that closes while it waits, and a
    // view opened in that moment would wait for the cancelled call until the next poll.
    refetchOnMount: "always",
    query: async ({ signal }) => {
      const known = cache.getQueryData<EventLog>(key);
      const answer = await events(known === undefined ? {} : { after: known.last }, { signal });
      return added(known, answer);
    },
  });
  usePolling(query);
  return query;
}
