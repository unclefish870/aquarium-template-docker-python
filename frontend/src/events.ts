// The events of the status page (LOG-09), from the API's event table (GET /api/v1/events, UI-18).

/** One event as the views show it: the time in local time, the fields as `name=value`. */
export interface EventEntry {
  time: string;
  level: string;
  event: string;
  error_id: string | null;
  details: string[];
}

/** One event as the API delivers it, oldest first. */
export interface StoredEvent {
  id: number;
  at: string;
  level: string;
  event: string;
  error_id: string | null;
  fields: Record<string, string | number | boolean | null>;
}

/** Loads the events, newest first. A redirect to the login (the session ended) is a failure. */
export async function loadEvents(source: string): Promise<EventEntry[]> {
  const response = await fetch(source, {
    headers: { Accept: "application/json" },
    redirect: "error",
  });
  if (!response.ok) {
    throw new Error(`${source}: HTTP ${response.status}`);
  }
  const body = (await response.json()) as { events: StoredEvent[] };
  return body.events.map(shown).reverse();
}

/** An event as the views show it. */
export function shown(entry: StoredEvent): EventEntry {
  return {
    time: localTime(new Date(entry.at)),
    level: entry.level,
    event: entry.event,
    error_id: entry.error_id,
    details: Object.entries(entry.fields).map(([name, value]) => `${name}=${String(value)}`),
  };
}

/** `YYYY-MM-DD HH:MM` in local time, as the CLI and the pages write times. */
function localTime(at: Date): string {
  const two = (value: number): string => String(value).padStart(2, "0");
  const day = `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`;
  return `${day} ${two(at.getHours())}:${two(at.getMinutes())}`;
}

/** Counts the events per level, in the order the levels first appear. */
export function countLevels(events: readonly EventEntry[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const entry of events) {
    counts.set(entry.level, (counts.get(entry.level) ?? 0) + 1);
  }
  return counts;
}
