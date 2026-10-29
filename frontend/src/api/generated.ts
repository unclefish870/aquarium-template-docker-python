// Generated from the OpenAPI document of the command catalog by scripts/generate_docs.py
// (UI-18); do not edit. Every call goes through api/http.ts.
import { z } from "zod";
import { type CallOptions, client } from "./http";

// Zod would try `new Function` for speed, which the CSP refuses and reports (SEC-08).
z.config({ jitless: true });

export const CSRF_COOKIE = "aquarium_csrf";

const api = client(CSRF_COOKIE);

// --- Results ------------------------------------------------------------------------

export type AccountList = {
  schema_version: number;
  accounts: {
    name: string;
    admin: boolean;
    two_factor: boolean;
    joined: string;
    last_login: string | null;
  }[];
  next: string | null;
};

export type AccountReport = {
  schema_version: number;
  name: string;
  admin: boolean;
  changed: boolean;
  signed_out: number;
};

export type BackupList = {
  schema_version: number;
  folder: string;
  backups: {
    name: string;
    created: string;
    version: string;
    size: number;
    encrypted: boolean;
  }[];
  same_device: boolean;
  next: string | null;
};

export type BackupReport = {
  schema_version: number;
  name: string;
  size: number;
  files: number;
  removed: string[];
  created: boolean;
};

export type DumpReport = {
  schema_version: number;
  folder: string;
  tables: {
    database: string;
    table: string;
    rows: number;
    file: string;
  }[];
  written: boolean;
};

export type ErrorOutput = {
  schema_version: number;
  error: {
    message: string;
    exit_code: number;
    error_id: string | null;
    argument: string | null;
  };
};

export type EventList = {
  schema_version: number;
  events: {
    id: number;
    at: string;
    level: "debug" | "info" | "warning" | "error" | "critical";
    event: string;
    error_id: string | null;
    fields: Record<string, string | number | number | boolean | null>;
  }[];
  last: number;
};

export type FileEntry = {
  schema_version: number;
  path: string;
  size: number;
  modified: string;
  folder: boolean;
};

export type FileList = {
  schema_version: number;
  folder: string;
  entries: {
    path: string;
    size: number;
    modified: string;
    folder: boolean;
  }[];
  next: string | null;
};

export type HealthReport = {
  schema_version: number;
  checks: {
    name: string;
    healthy: boolean;
  }[];
  healthy: boolean;
};

export type JobDetails = {
  schema_version: number;
  job: {
    id: number;
    command: string;
    task: string | null;
    state: "queued" | "running" | "interrupted" | "stopped" | "failed" | "finished";
    created: string;
    updated: string;
    counts: {
      pending: number;
      done: number;
      skipped: number;
      failed: number;
    };
    exit_code: number | null;
    actor: string | null;
    attempt: number;
    schedule: string | null;
  };
  arguments: Record<string, string | number | boolean | null>;
  failures: {
    item: string;
    error: string;
    params: Record<string, string | number | boolean | null>;
    error_id: string | null;
  }[];
  error: {
    key: string;
    params: Record<string, string | number | boolean | null>;
    exit_code: number;
    error_id: string | null;
  } | null;
  attempts: {
    attempt: number;
    ended: string;
    failure: {
      key: string;
      params: Record<string, string | number | boolean | null>;
      exit_code: number;
      error_id: string | null;
    };
  }[];
};

export type JobList = {
  schema_version: number;
  jobs: {
    id: number;
    command: string;
    task: string | null;
    state: "queued" | "running" | "interrupted" | "stopped" | "failed" | "finished";
    created: string;
    updated: string;
    counts: {
      pending: number;
      done: number;
      skipped: number;
      failed: number;
    };
    exit_code: number | null;
    actor: string | null;
    attempt: number;
    schedule: string | null;
  }[];
  next: string | null;
};

export type JobQueued = {
  schema_version: number;
  job: number;
};

export type JobReport = {
  schema_version: number;
  job: number | null;
  task: string;
  state: "queued" | "running" | "interrupted" | "stopped" | "failed" | "finished" | null;
  counts: {
    pending: number;
    done: number;
    skipped: number;
    failed: number;
  };
  failures: {
    item: string;
    error: string;
    params: Record<string, string | number | boolean | null>;
    error_id: string | null;
  }[];
  changes: string[];
  interrupted: number[];
  signal: boolean;
  failure_codes: number[];
};

export type JobStatus = {
  schema_version: number;
  job: {
    id: number;
    command: string;
    task: string | null;
    state: "queued" | "running" | "interrupted" | "stopped" | "failed" | "finished";
    created: string;
    updated: string;
    counts: {
      pending: number;
      done: number;
      skipped: number;
      failed: number;
    };
    exit_code: number | null;
    actor: string | null;
    attempt: number;
    schedule: string | null;
  };
  result: unknown;
  error: {
    message: string;
    exit_code: number;
    error_id: string | null;
    argument: string | null;
  } | null;
};

export type JobSummary = {
  schema_version: number;
  id: number;
  command: string;
  task: string | null;
  state: "queued" | "running" | "interrupted" | "stopped" | "failed" | "finished";
  created: string;
  updated: string;
  counts: {
    pending: number;
    done: number;
    skipped: number;
    failed: number;
  };
  exit_code: number | null;
  actor: string | null;
  attempt: number;
  schedule: string | null;
};

export type PreferencesReport = {
  schema_version: number;
  name: string;
  theme: "light" | "dark" | "system";
  changed: boolean;
};

export type RestoreReport = {
  schema_version: number;
  name: string;
  version: string;
  created: string;
  files: string[];
  replaced: string[];
  safety_backup: string | null;
  restored: boolean;
};

export type ScheduleList = {
  schema_version: number;
  schedules: {
    name: string;
    when: string;
    line: string;
    owner: string | null;
    enabled: boolean;
    version: number;
    next_run: string | null;
    last_run: {
      job: number;
      state: string;
      started: string;
      exit_code: number | null;
      error: string | null;
      error_id: string | null;
    } | null;
  }[];
  next: string | null;
};

export type ScheduleReport = {
  schema_version: number;
  schedule: {
    name: string;
    when: string;
    line: string;
    owner: string | null;
    enabled: boolean;
    version: number;
    next_run: string | null;
    last_run: {
      job: number;
      state: string;
      started: string;
      exit_code: number | null;
      error: string | null;
      error_id: string | null;
    } | null;
  };
  changed: boolean;
  removed: boolean;
  job: number | null;
  preview: string[];
};

export type Session = {
  schema_version: number;
  account: {
    name: string;
    admin: boolean;
    theme: "light" | "dark" | "system";
  };
  program: {
    name: string;
    version: string;
  };
  development: boolean;
};

export type SettingsView = {
  schema_version: number;
  entries: {
    key: string;
    value: string;
    default: string;
    source: "default" | "user" | "environment" | "argument";
  }[];
  changed: boolean;
  version: number;
};

export type StatusReport = {
  schema_version: number;
  program: string;
  version: string;
  python: string;
  architecture: string;
  language: string;
  log_files: boolean;
  volumes: {
    name: string;
    path: string;
    free_bytes: number | null;
    writable: boolean;
  }[];
  same_device: boolean;
  server: {
    running: boolean;
    cores: number;
    quota: string | null;
    workers: number | null;
    workers_by_cores: number;
    threads_limit: number;
    threads: number | null;
    stage: number | null;
    memory_used: number | null;
    memory_limit: number | null;
    memory_pressure: number | null;
  };
  data: {
    name: string;
    size: number;
  }[];
};

export type Texts = {
  schema_version: number;
  language: string;
  texts: Record<string, string>;
};

export type TwoFactorReport = {
  schema_version: number;
  name: string;
  enabled: boolean;
  recovery_codes: string[];
};

export type TwoFactorSetup = {
  schema_version: number;
  name: string;
  secret: string;
  uri: string;
  qr_svg: string;
};

export type UndoReport = {
  schema_version: number;
  job: number;
  restored: string[];
  removed: string[];
  skipped: string[];
  undone: boolean;
};

export type VerifyReport = {
  schema_version: number;
  name: string;
  files: number;
  problems: string[];
};

// --- Inputs, checked as the server checks them ----------------------------------

export const backupInput = z.object({
  dry_run: z.boolean().optional(),
});
export type BackupInput = z.infer<typeof backupInput>;

export const confirmationInput = z.object({
  password: z.string().min(1),
});
export type ConfirmationInput = z.infer<typeof confirmationInput>;

export const delScheduleInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelScheduleInput = z.infer<typeof delScheduleInput>;

export const delTwoFactorInput = z.object({
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelTwoFactorInput = z.infer<typeof delTwoFactorInput>;

export const delUserInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelUserInput = z.infer<typeof delUserInput>;

export const dirBackupInput = z.object({
  reverse: z.boolean().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirBackupInput = z.infer<typeof dirBackupInput>;

export const dirFileInput = z.object({
  path: z.string(),
  sort: z.enum(["name", "date", "size"]).optional(),
  reverse: z.boolean().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirFileInput = z.infer<typeof dirFileInput>;

export const dirJobInput = z.object({
  status: z.enum(["queued", "running", "interrupted", "stopped", "failed", "finished"]).optional(),
  schedule: z.string().optional(),
  reverse: z.boolean().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirJobInput = z.infer<typeof dirJobInput>;

export const dirScheduleInput = z.object({
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirScheduleInput = z.infer<typeof dirScheduleInput>;

export const dirUserInput = z.object({
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirUserInput = z.infer<typeof dirUserInput>;

export const dumpInput = z.object({
  reference: z.boolean().optional(),
  dry_run: z.boolean().optional(),
});
export type DumpInput = z.infer<typeof dumpInput>;

export const editPasswordInput = z.object({
  user: z.string().optional(),
  password: z.string().min(1),
  dry_run: z.boolean().optional(),
});
export type EditPasswordInput = z.infer<typeof editPasswordInput>;

export const editPreferenceInput = z.object({
  user: z.string().optional(),
  theme: z.enum(["light", "dark", "system"]).optional(),
  dry_run: z.boolean().optional(),
});
export type EditPreferenceInput = z.infer<typeof editPreferenceInput>;

export const editScheduleInput = z.object({
  name: z.string(),
  when: z.string().optional(),
  command: z.string().optional(),
  enabled: z.enum(["yes", "no"]).optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type EditScheduleInput = z.infer<typeof editScheduleInput>;

export const editTwoFactorInput = z.object({
  code: z.string(),
  dry_run: z.boolean().optional(),
});
export type EditTwoFactorInput = z.infer<typeof editTwoFactorInput>;

export const eventsInput = z.object({
  after: z.number().int().min(0).optional(),
  limit: z.number().int().min(0).max(1000).optional(),
});
export type EventsInput = z.infer<typeof eventsInput>;

export const jobInput = z.object({
  job: z.number().int().min(0),
});
export type JobInput = z.infer<typeof jobInput>;

export const newScheduleInput = z.object({
  name: z.string(),
  when: z.string(),
  command: z.string(),
  disabled: z.boolean().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type NewScheduleInput = z.infer<typeof newScheduleInput>;

export const newTwoFactorInput = z.object({
  dry_run: z.boolean().optional(),
});
export type NewTwoFactorInput = z.infer<typeof newTwoFactorInput>;

export const newUserInput = z.object({
  name: z.string(),
  password: z.string().min(1),
  admin: z.boolean().optional(),
  dry_run: z.boolean().optional(),
});
export type NewUserInput = z.infer<typeof newUserInput>;

export const restoreInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type RestoreInput = z.infer<typeof restoreInput>;

export const resumeJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
});
export type ResumeJobInput = z.infer<typeof resumeJobInput>;

export const retryJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
});
export type RetryJobInput = z.infer<typeof retryJobInput>;

export const runChecksumInput = z.object({
  folder: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type RunChecksumInput = z.infer<typeof runChecksumInput>;

export const runScheduleInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
});
export type RunScheduleInput = z.infer<typeof runScheduleInput>;

export const setReadInput = z.object({
  key: z.string().optional(),
});
export type SetReadInput = z.infer<typeof setReadInput>;

export const setInput = z.object({
  key: z.string().optional(),
  value: z.string().optional(),
  reset: z.boolean().optional(),
  dry_run: z.boolean().optional(),
});
export type SetInput = z.infer<typeof setInput>;

export const stopJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
});
export type StopJobInput = z.infer<typeof stopJobInput>;

export const typeFileInput = z.object({
  path: z.string(),
});
export type TypeFileInput = z.infer<typeof typeFileInput>;

export const typeJobInput = z.object({
  job: z.number().int().min(0),
});
export type TypeJobInput = z.infer<typeof typeJobInput>;

export const undoJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type UndoJobInput = z.infer<typeof undoJobInput>;

export const verifyInput = z.object({
  name: z.string(),
});
export type VerifyInput = z.infer<typeof verifyInput>;

// --- Calls ---------------------------------------------------------------------

/** this document (`openapi`) */
export function openapi(options?: CallOptions): Promise<Record<string, unknown>> {
  return api.call("GET", "/api/openapi.json", {}, options);
}

/** back up the program's data (`backup`) */
export function backup(
  input: BackupInput = {},
  options?: CallOptions,
): Promise<BackupReport | JobQueued> {
  return api.call("POST", "/api/v1/backup", input, options);
}

/** confirm the own password (`confirmation`) */
export function confirmation(
  input: ConfirmationInput,
  options?: CallOptions,
): Promise<void> {
  return api.call("POST", "/api/v1/confirmation", input, options);
}

/** delete a schedule (`del schedule`) */
export function delSchedule(
  input: DelScheduleInput,
  options?: CallOptions,
): Promise<ScheduleReport> {
  return api.call("DELETE", "/api/v1/del/schedule", input, options);
}

/** switch two-factor sign-in off (`del two-factor`) */
export function delTwoFactor(
  input: DelTwoFactorInput = {},
  options?: CallOptions,
): Promise<TwoFactorReport> {
  return api.call("DELETE", "/api/v1/del/two-factor", input, options);
}

/** delete an account (`del user`) */
export function delUser(
  input: DelUserInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("DELETE", "/api/v1/del/user", input, options);
}

/** list the backups (`dir backup`) */
export function dirBackup(
  input: DirBackupInput = {},
  options?: CallOptions,
): Promise<BackupList> {
  return api.call("GET", "/api/v1/dir/backup", input, options);
}

/** list the files in a folder (`dir file`) */
export function dirFile(
  input: DirFileInput,
  options?: CallOptions,
): Promise<FileList> {
  return api.call("GET", "/api/v1/dir/file", input, options);
}

/** list the jobs (`dir job`) */
export function dirJob(
  input: DirJobInput = {},
  options?: CallOptions,
): Promise<JobList> {
  return api.call("GET", "/api/v1/dir/job", input, options);
}

/** list the schedules (`dir schedule`) */
export function dirSchedule(
  input: DirScheduleInput = {},
  options?: CallOptions,
): Promise<ScheduleList> {
  return api.call("GET", "/api/v1/dir/schedule", input, options);
}

/** list the accounts (`dir user`) */
export function dirUser(
  input: DirUserInput = {},
  options?: CallOptions,
): Promise<AccountList> {
  return api.call("GET", "/api/v1/dir/user", input, options);
}

/** write the databases as CSV (`dump`) */
export function dump(
  input: DumpInput = {},
  options?: CallOptions,
): Promise<DumpReport | JobQueued> {
  return api.call("POST", "/api/v1/dump", input, options);
}

/** change a password (`edit password`) */
export function editPassword(
  input: EditPasswordInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("POST", "/api/v1/edit/password", input, options);
}

/** change preferences (`edit preference`) */
export function editPreference(
  input: EditPreferenceInput = {},
  options?: CallOptions,
): Promise<PreferencesReport> {
  return api.call("POST", "/api/v1/edit/preference", input, options);
}

/** change a schedule (`edit schedule`) */
export function editSchedule(
  input: EditScheduleInput,
  options?: CallOptions,
): Promise<ScheduleReport> {
  return api.call("POST", "/api/v1/edit/schedule", input, options);
}

/** switch two-factor sign-in on (`edit two-factor`) */
export function editTwoFactor(
  input: EditTwoFactorInput,
  options?: CallOptions,
): Promise<TwoFactorReport> {
  return api.call("POST", "/api/v1/edit/two-factor", input, options);
}

/** events for polling (`events`) */
export function events(
  input: EventsInput = {},
  options?: CallOptions,
): Promise<EventList> {
  return api.call("GET", "/api/v1/events", input, options);
}

/** check whether the program is healthy (`health`) */
export function health(options?: CallOptions): Promise<HealthReport> {
  return api.call("GET", "/api/v1/health", {}, options);
}

/** a job and its result (`job`) */
export function job(
  input: JobInput,
  options?: CallOptions,
): Promise<JobStatus> {
  const { job, ...query } = input;
  return api.call("GET", `/api/v1/jobs/${encodeURIComponent(String(job))}`, query, options);
}

/** run a command at set times (`new schedule`) */
export function newSchedule(
  input: NewScheduleInput,
  options?: CallOptions,
): Promise<ScheduleReport> {
  return api.call("POST", "/api/v1/new/schedule", input, options);
}

/** set up two-factor sign-in (`new two-factor`) */
export function newTwoFactor(
  input: NewTwoFactorInput = {},
  options?: CallOptions,
): Promise<TwoFactorSetup> {
  return api.call("POST", "/api/v1/new/two-factor", input, options);
}

/** create an account (`new user`) */
export function newUser(
  input: NewUserInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("POST", "/api/v1/new/user", input, options);
}

/** restore a backup (`restore`) */
export function restore(
  input: RestoreInput,
  options?: CallOptions,
): Promise<RestoreReport | JobQueued> {
  return api.call("POST", "/api/v1/restore", input, options);
}

/** continue a job (`resume job`) */
export function resumeJob(
  input: ResumeJobInput,
  options?: CallOptions,
): Promise<JobReport | JobQueued> {
  return api.call("POST", "/api/v1/resume/job", input, options);
}

/** repeat the failed items of a job (`retry job`) */
export function retryJob(
  input: RetryJobInput,
  options?: CallOptions,
): Promise<JobReport | JobQueued> {
  return api.call("POST", "/api/v1/retry/job", input, options);
}

/** write a checksum file for every file in a folder (`run checksum`) */
export function runChecksum(
  input: RunChecksumInput,
  options?: CallOptions,
): Promise<JobReport | JobQueued> {
  return api.call("POST", "/api/v1/run/checksum", input, options);
}

/** run a schedule now (`run schedule`) */
export function runSchedule(
  input: RunScheduleInput,
  options?: CallOptions,
): Promise<ScheduleReport> {
  return api.call("POST", "/api/v1/run/schedule", input, options);
}

/** the signed-in account and the program (`session`) */
export function session(options?: CallOptions): Promise<Session> {
  return api.call("GET", "/api/v1/session", {}, options);
}

/** show and change settings (`set`) */
export function setRead(
  input: SetReadInput = {},
  options?: CallOptions,
): Promise<SettingsView> {
  return api.call("GET", "/api/v1/set", input, options);
}

/** show and change settings (`set`) */
export function set(
  input: SetInput = {},
  options?: CallOptions,
): Promise<SettingsView> {
  return api.call("POST", "/api/v1/set", input, options);
}

/** show the state of the program (`status`) */
export function status(options?: CallOptions): Promise<StatusReport> {
  return api.call("GET", "/api/v1/status", {}, options);
}

/** stop a running job (`stop job`) */
export function stopJob(
  input: StopJobInput,
  options?: CallOptions,
): Promise<JobSummary> {
  return api.call("POST", "/api/v1/stop/job", input, options);
}

/** the texts of the interface (`texts`) */
export function texts(options?: CallOptions): Promise<Texts> {
  return api.call("GET", "/api/v1/texts", {}, options);
}

/** show one file (`type file`) */
export function typeFile(
  input: TypeFileInput,
  options?: CallOptions,
): Promise<FileEntry> {
  return api.call("GET", "/api/v1/type/file", input, options);
}

/** show one job (`type job`) */
export function typeJob(
  input: TypeJobInput,
  options?: CallOptions,
): Promise<JobDetails> {
  return api.call("GET", "/api/v1/type/job", input, options);
}

/** undo the changes of a job (`undo job`) */
export function undoJob(
  input: UndoJobInput,
  options?: CallOptions,
): Promise<UndoReport | JobQueued> {
  return api.call("POST", "/api/v1/undo/job", input, options);
}

/** check a backup (`verify`) */
export function verify(
  input: VerifyInput,
  options?: CallOptions,
): Promise<JobQueued> {
  return api.call("POST", "/api/v1/verify", input, options);
}

// --- Query keys of Pinia Colada, for the reading calls ----------------------------

export const keys = {
  openapi: () => ["api", "openapi"] as const,
  dirBackup: (input: DirBackupInput = {}) =>
    ["api", "dir_backup", input] as const,
  dirFile: (input: DirFileInput) =>
    ["api", "dir_file", input] as const,
  dirJob: (input: DirJobInput = {}) =>
    ["api", "dir_job", input] as const,
  dirSchedule: (input: DirScheduleInput = {}) =>
    ["api", "dir_schedule", input] as const,
  dirUser: (input: DirUserInput = {}) =>
    ["api", "dir_user", input] as const,
  events: (input: EventsInput = {}) =>
    ["api", "events", input] as const,
  health: () => ["api", "health"] as const,
  job: (input: JobInput) =>
    ["api", "job", input] as const,
  session: () => ["api", "session"] as const,
  setRead: (input: SetReadInput = {}) =>
    ["api", "set_read", input] as const,
  status: () => ["api", "status"] as const,
  texts: () => ["api", "texts"] as const,
  typeFile: (input: TypeFileInput) =>
    ["api", "type_file", input] as const,
  typeJob: (input: TypeJobInput) =>
    ["api", "type_job", input] as const,
} as const;

// --- What the catalog says of each command, for the interface -----------------------

export interface CommandInfo {
  /** The command's name, as the CLI writes it. */
  command: string;
  level: "read" | "operate" | "admin";
  /** Changing or deleting: the interface shows the dry run first (UI-07). */
  confirm: boolean;
  /** Runs only after a fresh confirmation of the own password (SEC-09). */
  reauthenticate: boolean;
  /** Sends `If-Match` with the version of the record (UI-08). */
  versioned: boolean;
  /** Runs as a job; the answer is `202` with its number. */
  queued: boolean;
}

export const commands = {
  backup: {
    command: "backup",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  delSchedule: {
    command: "del schedule",
    level: "operate",
    confirm: true,
    reauthenticate: false,
    versioned: true,
    queued: false,
  },
  delTwoFactor: {
    command: "del two-factor",
    level: "read",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
  },
  delUser: {
    command: "del user",
    level: "admin",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
  },
  dirBackup: {
    command: "dir backup",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  dirFile: {
    command: "dir file",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  dirJob: {
    command: "dir job",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  dirSchedule: {
    command: "dir schedule",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  dirUser: {
    command: "dir user",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  dump: {
    command: "dump",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  editPassword: {
    command: "edit password",
    level: "read",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
  },
  editPreference: {
    command: "edit preference",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  editSchedule: {
    command: "edit schedule",
    level: "operate",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
  },
  editTwoFactor: {
    command: "edit two-factor",
    level: "read",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
  },
  health: {
    command: "health",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  newSchedule: {
    command: "new schedule",
    level: "operate",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  newTwoFactor: {
    command: "new two-factor",
    level: "read",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
  },
  newUser: {
    command: "new user",
    level: "admin",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
  },
  restore: {
    command: "restore",
    level: "admin",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  resumeJob: {
    command: "resume job",
    level: "operate",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  retryJob: {
    command: "retry job",
    level: "operate",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  runChecksum: {
    command: "run checksum",
    level: "operate",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  runSchedule: {
    command: "run schedule",
    level: "operate",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  setRead: {
    command: "set",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
  },
  set: {
    command: "set",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
  },
  status: {
    command: "status",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  stopJob: {
    command: "stop job",
    level: "operate",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  typeFile: {
    command: "type file",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  typeJob: {
    command: "type job",
    level: "read",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
  },
  undoJob: {
    command: "undo job",
    level: "operate",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
  verify: {
    command: "verify",
    level: "admin",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
  },
} as const satisfies Record<string, CommandInfo>;
