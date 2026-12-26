// The API for the tests (UI-09): MSW handlers typed from the generated types, with the real texts of the English
// i18n file. Every test starts with these answers; a test changes one with `server.use()`.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";
import {
  type AccountList,
  type ActivityList,
  type BackupList,
  commands,
  type JobDetails,
  type JobList,
  type JobOutput,
  type LayoutReport, // aquarium:block dashboard
  type PolledEvents,
  type RoleList,
  type ScheduleList,
  type Session,
  type SettingsDefinition,
  type SettingsView,
  type StatusReport,
  type Texts,
  type UserSecretList, // aquarium:block user-secrets
} from "../src/api/generated";
import { keyOf } from "../src/app/rights";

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
  account: {
    name: "ada",
    admin: true,
    role: "admin",
    commands: null,
    theme: "system",
    language: "en",
    two_factor: false,
  },
  program: { name: "aquarium", version: "1.2.3" },
  development: false,
  https: false,
};

export const EVENTS: PolledEvents = {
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

/** What the fixed role `operate` grants, as the server says (catalog/rights.py): its own and those up to `operate`. */
const OPERATE = Object.values(commands)
  .filter((info) => info.grant === "own" || (info.grant === "role" && info.level !== "admin"))
  .map(keyOf);

/** The session of an account that is no administrator: the role `operate`. */
export const MEMBER: Session = {
  ...SESSION,
  account: {
    name: "ben",
    admin: false,
    role: "operate",
    commands: OPERATE,
    theme: "system",
    language: "en",
    two_factor: false,
  },
};

/** The roles: the fixed ones and one custom role. */
const ROLES: RoleList = {
  schema_version: 1,
  roles: [
    { name: "read", fixed: true, commands: [], accounts: 0 },
    { name: "operate", fixed: true, commands: [], accounts: 1 },
    { name: "admin", fixed: true, commands: [], accounts: 1 },
    { name: "auditor", fixed: false, commands: ["dir_audit"], accounts: 0 },
  ],
  next: null,
};

const HOUR = "2026-10-29T12:00:00+00:00";

export const STATUS: StatusReport = {
  schema_version: 1,
  program: "aquarium",
  version: "1.2.3",
  python: "3.14.0",
  architecture: "x86_64",
  language: "en",
  log_files: true,
  volumes: [
    { name: "config", path: "/config", free_bytes: 5_000_000_000, writable: true, files: null },
    {
      name: "data",
      path: "/data",
      free_bytes: 9_000_000_000,
      writable: true,
      files: {
        reach: "share",
        folders: true,
        atomic_rename: true,
        server_side_copy: false,
        range_reads: true,
        free_space: true,
        set_times: true,
      },
    },
  ],
  same_device: false,
  backup_key: "3f2a 91bc 0d4e 77a1",
  waiting_backups: 0,
  cleanups_due: [],
  connections: [],
  system: {
    architecture: "x86_64",
    cores: 4,
    cpu_quota: null,
    memory_limit: 2_000_000_000,
    python: "3.14.0",
    django: "6.0",
    granian: "2.5",
    base_image: "debian:13-slim@sha256:4876",
  },
  tools: [],
  server: {
    running: true,
    cores: 4,
    quota: null,
    workers: 4,
    workers_min: 2,
    workers_by_cores: 4,
    threads_limit: 32,
    threads: 9,
    stage: 0,
    memory_used: 600_000_000,
    memory_limit: 2_000_000_000,
    memory_pressure: 0.5,
    regulator: "steady",
    regulator_change: "up",
    regulator_why: "cpu",
    caches_used: 64_000_000,
    caches_budget: 128_000_000,
    // aquarium:begin part rack-cache
    rack_most: 512_000_000,
    cache_tmpfs: 1_024_000_000,
    // aquarium:end part rack-cache
    workers_most: 3,
    workers_ceiling: 3, // aquarium:part worker-limit
    draining: 0,
    jobs_most: 8,
    jobs_ceiling: null,
    steward_requests: 51,
    mcp_steward_requests: 12,
    shm_size: 1_073_741_824,
    shm_used: 2_000_000,
    // aquarium:begin part rack-cache
    cache_rack: 8_000_000,
    cache_entries: 120,
    // aquarium:end part rack-cache
    // aquarium:begin variant reef
    scribe_queue: 0,
    scribe_failed: 0,
    // aquarium:end variant reef
    watched: 7,
    crashes: 0,
    freezes: 0,
  },
  data: [],
  last_day: {
    minutes: 2,
    memory_peak: 30,
    stage_peak: 0,
    jobs_peak: 1,
    requests: 12,
    jobs: Array.from({ length: 24 }, (_, index) => ({
      hour: new Date(Date.parse(HOUR) - (23 - index) * 3_600_000).toISOString(),
      finished: index === 23 ? 3 : 0,
      failed: index === 23 ? 1 : 0,
      stopped: 0,
    })),
  },
};

/** A job as `dir job` lists it; `changes` replaces fields. */
export function job(changes: Partial<JobList["jobs"][number]> = {}): JobList["jobs"][number] {
  return {
    id: 7,
    command: "run_scan",
    task: "scan",
    state: "running",
    created: "2026-10-29T11:50:00+00:00",
    updated: "2026-10-29T11:55:00+00:00",
    counts: { pending: 6, done: 3, skipped: 0, failed: 1 },
    exit_code: null,
    actor: "ada",
    attempt: 1,
    schedule: null,
    cpu: 85.5,
    memory: 412_300_000,
    started: "2026-10-29T11:50:05+00:00",
    ended: null,
    approval: null,
    ...changes,
  };
}

/** The question of a job that waits for a person's approval (DAT-10). */
export function question(
  changes: Partial<NonNullable<JobList["jobs"][number]["approval"]>> = {},
): NonNullable<JobList["jobs"][number]["approval"]> {
  return {
    id: "5vJ0cWcTgA0mQb2nZ8xKlw",
    question: "export",
    params: { file: "a.txt" },
    needs_input: true,
    expires: "2026-10-30T11:55:00+00:00",
    ...changes,
  };
}

export const DETAILS: JobDetails = {
  schema_version: 1,
  job: job(),
  arguments: { folder: "/data/photos" },
  failures: [
    {
      item: "/data/photos/a.jpg",
      error: "file_missing",
      params: { path: "a.jpg" },
      error_id: null,
    },
  ],
  error: null,
  attempts: [],
  output: null,
  result: null,
};

const OUTPUT: JobOutput = {
  schema_version: 1,
  lines: [
    { id: 1, stream: "stderr", text: "ts=2026-10-29 level=info event=job_started" },
    { id: 2, stream: "stdout", text: "\u001b[31mred\u001b[0m and plain" },
  ],
  last: 2,
  dropped: 0,
  removed: false,
};

export const ACTIVITY: ActivityList = {
  schema_version: 1,
  samples: [
    {
      at: "2026-10-29T12:00:00+00:00",
      memory_used: 500,
      memory_limit: 1000,
      memory_pressure: 1.5,
      stage: 0,
      jobs_running: 1,
      jobs_waiting: 2,
      requests: null,
    },
    {
      at: "2026-10-29T12:01:00+00:00",
      memory_used: 600,
      memory_limit: 1000,
      memory_pressure: 2,
      stage: 2,
      jobs_running: 1,
      jobs_waiting: 0,
      requests: 12,
    },
  ],
  last: "2026-10-29T12:01:00+00:00",
};

export const SCHEDULES: ScheduleList = {
  schema_version: 1,
  schedules: [
    {
      name: "backup",
      when: "0 3 * * *",
      timing: { every: "day", count: null, minute: 0, hour: 3, weekday: null, day: null },
      line: "backup",
      owner: null,
      held: false,
      version: 2,
      next_run: "2026-10-30T02:00:00+00:00",
      last_run: {
        job: 5,
        state: "finished",
        started: "2026-10-29T02:00:00+00:00",
        exit_code: 0,
        error: null,
        error_id: null,
      },
      upcoming: [
        "2026-10-30T02:00:00+00:00",
        "2026-10-31T02:00:00+00:00",
        "2026-11-01T02:00:00+00:00",
      ],
      preset: true,
    },
  ],
  next: null,
};

export const BACKUPS: BackupList = {
  schema_version: 1,
  folder: "/data/backups",
  backups: [
    {
      name: "aquarium-2026-10-29T02-00-00Z.tar.gz",
      created: "2026-10-29T02:00:00+00:00",
      version: "1.2.3",
      size: 2_500_000,
      encrypted: false,
      checked: {
        at: "2026-10-29T03:00:00+00:00",
        sound: true,
        files: 12,
        problems: 0,
        other_key: true,
      },
      waiting: false,
    },
  ],
  same_device: false,
  next: null,
};

type DefinedSetting = SettingsDefinition["groups"][number]["settings"][number];

function setting(
  fields: Partial<DefinedSetting> & Pick<DefinedSetting, "key" | "type" | "default">,
): DefinedSetting {
  const [group = ""] = fields.key.split(".");
  return {
    group,
    scopes: ["system"],
    change: "admin",
    label: `settings.label.${fields.key}`,
    help: `settings.help.${fields.key}`,
    widget: { bool: "switch", int: "number", float: "number", enum: "select", string: "text" }[
      fields.type
    ] as DefinedSetting["widget"],
    restart: false,
    environment: null,
    minimum: null,
    maximum: null,
    step: null,
    pattern: null,
    choices: [],
    language: null,
    multiple: false,
    unit: null,
    enabled_when: null,
    ...fields,
  };
}

/** A small definition like the shipped one: preferences of every scope, settings of the program only. */
export const DEFINITION: SettingsDefinition = {
  schema_version: 1,
  scopes: ["system", "role", "user"],
  roles: ["admin", "user"],
  groups: [
    {
      name: "ui",
      label: "settings.group.ui",
      settings: [
        setting({
          key: "ui.language",
          type: "enum",
          default: "en",
          scopes: ["system", "role", "user"],
          change: "owner",
          choices: [
            "en",
            // aquarium:begin language de
            "de",
            // aquarium:end language de
          ],
        }),
        setting({
          key: "ui.theme",
          type: "enum",
          default: "system",
          scopes: ["system", "role", "user"],
          change: "owner",
          choices: ["system", "light", "dark"],
        }),
      ],
    },
    {
      name: "log",
      label: "settings.group.log",
      settings: [
        setting({
          key: "log.level",
          type: "enum",
          default: "info",
          restart: true,
          environment: "LOG_LEVEL",
          choices: ["debug", "info", "warning", "error", "critical"],
        }),
        setting({ key: "log.files", type: "bool", default: "false", restart: true }),
      ],
    },
    {
      name: "web",
      label: "settings.group.web",
      settings: [
        setting({
          key: "web.allowed_hosts",
          type: "string",
          default: "",
          pattern: "([A-Za-z0-9.\\-]+(, *[A-Za-z0-9.\\-]+)*)?",
        }),
      ],
    },
  ],
};

/** The program's values as `set` shows them. */
export const SETTINGS: SettingsView = {
  schema_version: 1,
  entries: [
    { key: "ui.language", value: "en", default: "en", source: "default" },
    { key: "ui.theme", value: "dark", default: "system", source: "system" },
    { key: "log.level", value: "debug", default: "info", source: "environment" },
    { key: "log.files", value: "false", default: "false", source: "default" },
    { key: "web.allowed_hosts", value: "", default: "", source: "default" },
  ],
  changed: false,
  version: 7,
  before: [],
};

export const ACCOUNTS: AccountList = {
  schema_version: 1,
  accounts: [
    {
      name: "ada",
      role: "admin",
      two_factor: false,
      joined: "2026-10-01T10:00:00+00:00",
      last_login: null,
    },
    {
      name: "ben",
      role: "operate",
      two_factor: false,
      joined: "2026-10-02T10:00:00+00:00",
      last_login: null,
    },
  ],
  next: null,
};

// aquarium:begin block dashboard
const LAYOUTS: LayoutReport = {
  schema_version: 1,
  account: "ada",
  version: 0,
  dashboards: [],
  changed: false,
};
// aquarium:end block dashboard

const json = (body: object) => () => HttpResponse.json(body);

export const answers = {
  session: (session: Session = SESSION) =>
    http.get("/api/v1/session", () => HttpResponse.json(session)),
  texts: (texts: Texts = TEXTS) => http.get("/api/v1/texts", () => HttpResponse.json(texts)),
  events: (list: PolledEvents = EVENTS) =>
    http.get("/api/v1/events", () => HttpResponse.json(list)),
  status: (report: StatusReport = STATUS) => http.get("/api/v1/status", json(report)),
  jobs: (jobs: JobList["jobs"] = []) =>
    http.get("/api/v1/dir/job", json({ schema_version: 1, jobs, next: null })),
  job: (details: JobDetails = DETAILS) => http.get("/api/v1/type/job", json(details)),
  output: (output: JobOutput = OUTPUT) => http.get("/api/v1/jobs/:job/output", json(output)),
  activity: (list: ActivityList = ACTIVITY) => http.get("/api/v1/activity", json(list)),
  schedules: (list: ScheduleList = SCHEDULES) => http.get("/api/v1/dir/schedule", json(list)),
  backups: (list: BackupList = BACKUPS) => http.get("/api/v1/dir/backup", json(list)),
  definition: (definition: SettingsDefinition = DEFINITION) =>
    http.get("/api/v1/settings/definition", json(definition)),
  settings: (view: SettingsView = SETTINGS) => http.get("/api/v1/set", json(view)),
  accounts: (list: AccountList = ACCOUNTS) => http.get("/api/v1/dir/user", json(list)),
  roles: (list: RoleList = ROLES) => http.get("/api/v1/dir/role", json(list)),
  // aquarium:begin block dashboard
  layouts: (report: LayoutReport = LAYOUTS) => http.get("/api/v1/type/layout", json(report)),
  // aquarium:end block dashboard
  // aquarium:begin block user-secrets
  userSecrets: (secrets: UserSecretList["secrets"] = []) =>
    http.get(
      "/api/v1/dir/user-secret",
      json({ schema_version: 1, user: "ada", secrets, next: null } satisfies UserSecretList),
    ),
  // aquarium:end block user-secrets
};

export const server = setupServer(
  answers.session(),
  answers.texts(),
  answers.events(),
  answers.status(),
  answers.jobs(),
  answers.job(),
  answers.output(),
  answers.activity(),
  answers.schedules(),
  answers.backups(),
  answers.definition(),
  answers.settings(),
  answers.accounts(),
  answers.roles(),
  answers.layouts(), // aquarium:block dashboard
  answers.userSecrets(), // aquarium:block user-secrets
);
