// Events and texts as the server hands them over.
import type { EventEntry, StoredEvent } from "../src/events";
import type { Texts } from "../src/texts";

export const EVENTS: EventEntry[] = [
  {
    time: "2026-10-23 10:02",
    level: "error",
    event: "command_failed",
    error_id: "E-1A2B",
    details: ["error=tool_failed"],
  },
  {
    time: "2026-10-23 10:01",
    level: "warning",
    event: "request_rejected",
    error_id: null,
    details: ["reason=host", "path=/status"],
  },
  {
    time: "2026-10-23 10:00",
    level: "warning",
    event: "login_failed",
    error_id: null,
    details: [],
  },
];

export const TEXTS: Texts = {
  "web.status.no_events": "No warnings or errors since the start.",
  "web.status.time": "Time",
  "web.status.level": "Level",
  "web.status.event": "Event",
  "web.status.error_id": "Error ID",
  "web.status.details": "Details",
  "vue.events.search": "Search the events",
  "vue.events.levels": "Levels",
  "vue.events.shown": "{shown} of {total} events shown",
  "vue.events.none_match": "No event matches the filter.",
  "vue.events.loading": "Loading the events …",
  "vue.events.failed": "The events could not be loaded.",
  "vue.app.overview": "Overview",
  "vue.app.events": "Events",
  "vue.app.by_level": "Events by level",
  "vue.app.count": "{level}: {count}",
  "vue.app.newest": "Newest event",
  "vue.app.reload": "Reload",
  "vue.app.nav": "Views",
};

/** Answers fetch with the events as the API sends them, or fails as a redirect to the login would. */
export function answerWith(events: EventEntry[] | "redirect"): typeof fetch {
  return async () => {
    if (events === "redirect") {
      throw new TypeError("Failed to fetch");
    }
    const stored = events.map((entry, index) => toStored(entry, events.length - index)).reverse();
    return new Response(
      JSON.stringify({ schema_version: 1, events: stored, last: events.length }),
      {
        headers: { "Content-Type": "application/json" },
      },
    );
  };
}

/** An event of the views as the API would store it; the time is local, as the views show it. */
function toStored(entry: EventEntry, id: number): StoredEvent {
  const fields = Object.fromEntries(entry.details.map((detail) => detail.split("=", 2)));
  return {
    id,
    at: `${entry.time.replace(" ", "T")}:00`,
    level: entry.level,
    event: entry.event,
    error_id: entry.error_id,
    fields,
  };
}
