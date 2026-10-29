// The API for the tests (UI-09): MSW handlers typed from the generated types, with the real texts of the English
// i18n file. Every test starts with these answers; a test changes one with `server.use()`.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";
import type { EventList, Session, Texts } from "../src/api/generated";

type Tree = { [key: string]: string | Tree };

function flatten(tree: Tree, prefix = ""): Record<string, string> {
  return Object.fromEntries(
    Object.entries(tree).flatMap(([key, value]) =>
      typeof value === "string"
        ? [[prefix + key, value]]
        : Object.entries(flatten(value, `${prefix}${key}.`)),
    ),
  );
}

const english = JSON.parse(
  readFileSync(resolve(import.meta.dirname, "../../config/frontend/i18n/en.json"), "utf-8"),
) as Tree;

export const TEXTS: Texts = { schema_version: 1, language: "en", texts: flatten(english) };

export const SESSION: Session = {
  schema_version: 1,
  account: { name: "ada", admin: true, theme: "system" },
  program: { name: "aquarium", version: "1.2.3" },
  development: false,
};

export const EVENTS: EventList = {
  schema_version: 1,
  events: [
    {
      id: 1,
      at: "2026-10-23T10:00:00+00:00",
      level: "warning",
      event: "login_failed",
      error_id: null,
      fields: {},
    },
    {
      id: 2,
      at: "2026-10-23T10:01:00+00:00",
      level: "warning",
      event: "request_rejected",
      error_id: null,
      fields: { reason: "host", path: "/status" },
    },
    {
      id: 3,
      at: "2026-10-23T10:02:00+00:00",
      level: "error",
      event: "command_failed",
      error_id: "E-1A2B",
      fields: { error: "tool_failed" },
    },
  ],
  last: 3,
};

/** The session of an account that is no administrator. */
export const MEMBER: Session = {
  ...SESSION,
  account: { name: "ben", admin: false, theme: "system" },
};

export const answers = {
  session: (session: Session = SESSION) =>
    http.get("/api/v1/session", () => HttpResponse.json(session)),
  texts: (texts: Texts = TEXTS) => http.get("/api/v1/texts", () => HttpResponse.json(texts)),
  events: (list: EventList = EVENTS) => http.get("/api/v1/events", () => HttpResponse.json(list)),
};

export const server = setupServer(answers.session(), answers.texts(), answers.events());
