// The events of the status page (LOG-09), as the server's JSON endpoint delivers them.

/** One event; the server formats the time in the page's language. */
export interface EventEntry {
  time: string;
  level: string;
  event: string;
  error_id: string | null;
  details: string[];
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
  const body = (await response.json()) as { events: EventEntry[] };
  return body.events;
}

/** Counts the events per level, in the order the levels first appear. */
export function countLevels(events: readonly EventEntry[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const entry of events) {
    counts.set(entry.level, (counts.get(entry.level) ?? 0) + 1);
  }
  return counts;
}
