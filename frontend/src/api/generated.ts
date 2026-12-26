// Generated from the OpenAPI document of the command catalog by scripts/generate_docs.py
// (UI-18); do not edit. Every call goes through api/http.ts.
import { z } from "zod";
import { type CallOptions, client } from "./http";

// Zod would try `new Function` for speed, which the CSP refuses and reports (SEC-08).
z.config({ jitless: true });

export const CSRF_COOKIE = "aquarium_csrf";

const api = client(CSRF_COOKIE);

// --- Results ------------------------------------------------------------------------

export type About = {
  schema_version: number;
  name: string;
  version: string;
  python: string;
  architecture: string;
  description: string;
  repository: string;
  license: string;
  aquarium: {
    version: string;
    repository: string;
    license: string;
    copyright: string;
    variant: string;
  };
  banner: string;
  components: ComponentNotice[];
  notice_texts: Record<string, string>;
};

export type AccessList = {
  schema_version: number;
  accesses: {
    name: string;
    user: string;
    kind: "token" | "client" | "connection";
    role: string;
    created: string;
    expires: string | null;
    last_used: string | null;
    expired: boolean;
    origin: string | null;
  }[];
  next: string | null;
  offer: {
    roles: {
      name: string;
      admin_level: boolean;
    }[];
    days: number;
  };
};

export type AccessReport = {
  schema_version: number;
  access: {
    name: string;
    user: string;
    kind: "token" | "client" | "connection";
    role: string;
    created: string;
    expires: string | null;
    last_used: string | null;
    expired: boolean;
    origin: string | null;
  };
  changed: boolean;
  token: string | null;
  client_id: string | null;
  secret: string | null;
};

export type AccountList = {
  schema_version: number;
  accounts: {
    name: string;
    role: string;
    two_factor: boolean;
    joined: string;
    last_login: string | null;
  }[];
  next: string | null;
};

export type AccountReport = {
  schema_version: number;
  name: string;
  role: string;
  changed: boolean;
  signed_out: number;
  cleanups_due: string[];
};

export type ActivityList = {
  schema_version: number;
  samples: {
    at: string;
    memory_used: number | null;
    memory_limit: number | null;
    memory_pressure: number | null;
    stage: number | null;
    jobs_running: number;
    jobs_waiting: number;
    requests: number | null;
  }[];
  last: string | null;
};

export type AuditList = {
  schema_version: number;
  entries: {
    id: number;
    at: string;
    actor: string | null;
    way: "cli" | "web" | "api" | "mcp" | "schedule";
    command: string;
    arguments: Record<string, string | number | boolean | null>;
    exit_code: number;
    error: string | null;
    changes: {
      subject: string;
      before: string | null;
      after: string | null;
    }[];
    access: string | null;
  }[];
  next: string | null;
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
    checked: {
      at: string;
      sound: boolean;
      files: number;
      problems: number;
      other_key: boolean;
    } | null;
    waiting: boolean;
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
  waiting: boolean;
  external_tables: number | null;
};

export type ChecksumRunList = {
  schema_version: number;
  runs: {
    id: number;
    job: number;
    folder: string;
    files: number;
    changed: number;
    failed: number;
    started: string;
    ended: string;
    account: string | null;
  }[];
  next: string | null;
};

export type ComponentNotice = {
  name: string;
  version: string;
  ecosystem: string;
  license: string;
  inclusion: string;
  kind: string;
  part_of: string;
  source: string;
  notice: string;
  texts: string[];
};

export type ConnectionCheck = {
  schema_version: number;
  connection: {
    name: string;
    need: string;
    multiple: boolean;
    purpose: string;
    auth_offered: ("none" | "bearer" | "header" | "basic" | "password" | "key")[];
    set_up: boolean;
    base_url: string | null;
    auth: "none" | "bearer" | "header" | "basic" | "password" | "key" | null;
    header: string | null;
    secret: "docker" | "stored" | "unreadable" | "missing" | "none";
    without_tls: boolean;
    timeout_seconds: number;
    changed: string | null;
    kind: "http" | "webdav" | "sftp";
    host_key: string | null;
  };
  reachable: boolean | null;
  status: number | null;
  ms: number | null;
  error: string | null;
};

export type ConnectionList = {
  schema_version: number;
  connections: {
    name: string;
    need: string;
    multiple: boolean;
    purpose: string;
    auth_offered: ("none" | "bearer" | "header" | "basic" | "password" | "key")[];
    set_up: boolean;
    base_url: string | null;
    auth: "none" | "bearer" | "header" | "basic" | "password" | "key" | null;
    header: string | null;
    secret: "docker" | "stored" | "unreadable" | "missing" | "none";
    without_tls: boolean;
    timeout_seconds: number;
    changed: string | null;
    kind: "http" | "webdav" | "sftp";
    host_key: string | null;
  }[];
  next: string | null;
  offer: {
    needs: {
      name: string;
      purpose: string;
      auth_offered: ("none" | "bearer" | "header" | "basic" | "password" | "key")[];
    }[];
    orphaned: string[];
  };
};

export type ConnectionReport = {
  schema_version: number;
  connection: {
    name: string;
    need: string;
    multiple: boolean;
    purpose: string;
    auth_offered: ("none" | "bearer" | "header" | "basic" | "password" | "key")[];
    set_up: boolean;
    base_url: string | null;
    auth: "none" | "bearer" | "header" | "basic" | "password" | "key" | null;
    header: string | null;
    secret: "docker" | "stored" | "unreadable" | "missing" | "none";
    without_tls: boolean;
    timeout_seconds: number;
    changed: string | null;
    kind: "http" | "webdav" | "sftp";
    host_key: string | null;
  };
  changed: boolean;
};

export type ErrorDetails = {
  schema_version: number;
  id: number;
  at: string;
  level: string;
  event: string;
  error_id: string;
  fields: Record<string, string | number | boolean | null>;
  traceback: string | null;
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

export type ErrorsLogged = {
  schema_version: number;
  error_ids: (string | null)[];
};

export type EventList = {
  schema_version: number;
  events: {
    id: number;
    at: string;
    level: string;
    event: string;
    error_id: string | null;
    fields: Record<string, string | number | boolean | null>;
  }[];
  next: string | null;
};

export type ExclusionList = {
  schema_version: number;
  exclusions: {
    name: string;
    pattern: string;
    owner: string | null;
    created: string;
  }[];
  next: string | null;
};

export type ExclusionReport = {
  schema_version: number;
  exclusion: {
    name: string;
    pattern: string;
    owner: string | null;
    created: string;
  };
  changed: boolean;
  removed: boolean;
};

export type ExportReport = {
  schema_version: number;
  list: string;
  rows: number;
  file: string | null;
  size: number;
};

export type ExternalMigrationReport = {
  schema_version: number;
  database: string;
  revisions: {
    revision: string;
    message: string;
  }[];
  applied: boolean;
};

export type FileArchived = {
  schema_version: number;
  path: string;
  archived: string;
  size: number;
  changed: boolean;
};

export type FileCheck = {
  schema_version: number;
  path: string;
  status: "intact" | "changed" | "unknown";
  sha256: string;
  recorded: {
    path: string;
    sha256: string;
    size: number;
    recorded: string;
  } | null;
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
    required: boolean;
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
    cpu: number | null;
    memory: number | null;
    started: string | null;
    ended: string | null;
    approval: {
      id: string;
      question: string;
      params: Record<string, string | number | boolean | null>;
      needs_input: boolean;
      expires: string;
    } | null;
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
  output: {
    lines: {
      id: number;
      stream: "stdout" | "stderr";
      text: string;
    }[];
    last: number;
    dropped: number;
    removed: boolean;
  } | null;
  result: unknown;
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
    cpu: number | null;
    memory: number | null;
    started: string | null;
    ended: string | null;
    approval: {
      id: string;
      question: string;
      params: Record<string, string | number | boolean | null>;
      needs_input: boolean;
      expires: string;
    } | null;
  }[];
  next: string | null;
};

export type JobOutput = {
  schema_version: number;
  lines: {
    id: number;
    stream: "stdout" | "stderr";
    text: string;
  }[];
  last: number;
  dropped: number;
  removed: boolean;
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
    cpu: number | null;
    memory: number | null;
    started: string | null;
    ended: string | null;
    approval: {
      id: string;
      question: string;
      params: Record<string, string | number | boolean | null>;
      needs_input: boolean;
      expires: string;
    } | null;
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
  cpu: number | null;
  memory: number | null;
  started: string | null;
  ended: string | null;
  approval: {
    id: string;
    question: string;
    params: Record<string, string | number | boolean | null>;
    needs_input: boolean;
    expires: string;
  } | null;
};

export type LayoutReport = {
  schema_version: number;
  account: string;
  version: number;
  dashboards: {
    name: string;
    places: {
      id: string;
      x: number;
      y: number;
      w: number;
      h: number;
    }[];
  }[];
  changed: boolean;
};

export type MetricList = {
  schema_version: number;
  series: {
    name: "request" | "sqlite_commit" | "sqlite_retry" | "cache_wait" | "cache_refused" | "web_vital";
    labels: Record<string, string>;
    count: number;
    total: number;
    largest: number;
  }[];
  next: string | null;
};

export type PasswordCheck = {
  schema_version: number;
  problems: string[];
};

export type PolledEvents = {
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

export type PreferencesExport = {
  schema_version: number;
  account: string;
  values: number;
  file: string | null;
  documents: string[];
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
  signer: string;
  other_key: boolean;
  confirm_key: boolean;
  external: boolean;
  external_database: string | null;
  external_tables: string[];
  external_missing: boolean;
  checks: {
    check: string;
    checked: number;
    missing: number;
    changed: number;
    unrecorded: number;
    examples: string[];
    command: string;
    error_id: string | null;
  }[];
};

export type RestoreState = {
  schema_version: number;
  state: "running" | "done" | "failed";
  error: string | null;
};

export type RoleList = {
  schema_version: number;
  roles: {
    name: string;
    fixed: boolean;
    commands: string[];
    accounts: number;
  }[];
  next: string | null;
};

export type RoleReport = {
  schema_version: number;
  name: string;
  fixed: boolean;
  commands: string[];
  accounts: number;
  changed: boolean;
};

export type ScheduleList = {
  schema_version: number;
  schedules: {
    name: string;
    when: string;
    timing: {
      every: "minutes" | "hours" | "day" | "week" | "month" | "custom";
      count: number | null;
      minute: number | null;
      hour: number | null;
      weekday: number | null;
      day: number | null;
    };
    line: string;
    owner: string | null;
    held: boolean;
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
    upcoming: string[];
    preset: boolean;
  }[];
  next: string | null;
};

export type ScheduleReport = {
  schema_version: number;
  schedule: {
    name: string;
    when: string;
    timing: {
      every: "minutes" | "hours" | "day" | "week" | "month" | "custom";
      count: number | null;
      minute: number | null;
      hour: number | null;
      weekday: number | null;
      day: number | null;
    };
    line: string;
    owner: string | null;
    held: boolean;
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
    upcoming: string[];
    preset: boolean;
  };
  changed: boolean;
  removed: boolean;
  job: number | null;
  preview: string[];
  before: {
    name: string;
    when: string;
    timing: {
      every: "minutes" | "hours" | "day" | "week" | "month" | "custom";
      count: number | null;
      minute: number | null;
      hour: number | null;
      weekday: number | null;
      day: number | null;
    };
    line: string;
    owner: string | null;
    held: boolean;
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
    upcoming: string[];
    preset: boolean;
  } | null;
};

export type Session = {
  schema_version: number;
  account: {
    name: string;
    admin: boolean;
    role: string;
    commands: string[] | null;
    theme: "light" | "dark" | "system";
    language: "en" | "de";
    two_factor: boolean | null;
  };
  program: {
    name: string;
    version: string;
  };
  development: boolean;
  https: boolean;
};

export type SettingsDefinition = {
  schema_version: number;
  scopes: ("system" | "role" | "user")[];
  roles: string[];
  groups: {
    name: string;
    label: string;
    settings: {
      key: string;
      group: string;
      type: "bool" | "int" | "float" | "enum" | "string";
      default: string;
      scopes: ("system" | "role" | "user")[];
      change: "admin" | "owner" | "person";
      label: string;
      help: string;
      widget: "switch" | "number" | "select" | "text" | "code";
      restart: boolean;
      environment: string | null;
      minimum: number | null;
      maximum: number | null;
      step: number | null;
      pattern: string | null;
      choices: string[];
      language: "json" | "yaml" | "toml" | "markdown" | null;
      multiple: boolean;
      unit: string | null;
      enabled_when: {
        key: string;
        value: string;
      } | null;
    }[];
  }[];
};

export type SettingsExport = {
  schema_version: number;
  file: string;
  name: string;
  values: number;
  written: boolean;
  waiting: boolean;
};

export type SettingsImport = {
  schema_version: number;
  file: string;
  values: number;
  changes: {
    value: {
      scope: "system" | "role" | "user";
      subject: string;
      key: string;
      value: string;
    };
    before: string;
  }[];
  skipped: {
    value: {
      scope: "system" | "role" | "user";
      subject: string;
      key: string;
      value: string;
    };
    reason: string;
  }[];
  changed: boolean;
  documents: string[];
};

export type SettingsView = {
  schema_version: number;
  entries: {
    key: string;
    value: string;
    default: string;
    source: "default" | "system" | "role" | "user" | "environment" | "argument";
  }[];
  changed: boolean;
  version: number;
  before: {
    key: string;
    value: string;
    default: string;
    source: "default" | "system" | "role" | "user" | "environment" | "argument";
  }[];
};

export type SetupPreview = {
  schema_version: number;
  backup: string;
  signed_by: string | null;
  internal_only: boolean;
};

export type SignInStep = {
  schema_version: number;
  step: "done" | "code" | "enroll" | "recovery";
  next: string;
  secret: string | null;
  qr: {
    side: number;
    path: string;
  } | null;
  recovery_codes: string[];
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
    files: {
      reach: "local" | "share" | "remote";
      folders: boolean;
      atomic_rename: boolean;
      server_side_copy: boolean;
      range_reads: boolean;
      free_space: boolean;
      set_times: boolean;
    } | null;
  }[];
  same_device: boolean;
  server: {
    running: boolean;
    cores: number;
    quota: string | null;
    workers: number | null;
    workers_min: number;
    workers_by_cores: number;
    threads_limit: number;
    threads: number | null;
    stage: number | null;
    memory_used: number | null;
    memory_limit: number | null;
    memory_pressure: number | null;
    regulator: string | null;
    regulator_change: string | null;
    regulator_why: string | null;
    caches_used: number | null;
    caches_budget: number | null;
    rack_most: number | null;
    cache_tmpfs: number | null;
    workers_most: number | null;
    workers_ceiling: number | null;
    draining: number;
    jobs_most: number | null;
    jobs_ceiling: number | null;
    steward_requests: number | null;
    mcp_steward_requests: number | null;
    shm_size: number | null;
    shm_used: number | null;
    cache_rack: number | null;
    cache_entries: number | null;
    scribe_queue: number | null;
    scribe_failed: number | null;
    watched: number | null;
    crashes: number | null;
    freezes: number | null;
  };
  data: {
    name: string;
    size: number;
  }[];
  last_day: {
    minutes: number;
    memory_peak: number | null;
    stage_peak: number | null;
    jobs_peak: number;
    requests: number;
    jobs: {
      hour: string;
      finished: number;
      failed: number;
      stopped: number;
    }[];
  };
  backup_key: string | null;
  waiting_backups: number;
  cleanups_due: {
    user: string | null;
    cleanups: string[];
  }[];
  connections: {
    name: string;
    target: string | null;
    configured: boolean;
    reachable: boolean | null;
    seconds: number | null;
    migrations: "current" | "outdated" | "too_new" | null;
    capabilities: {
      dialect: string;
      transactional_ddl: boolean;
      migration_lock: boolean;
      backup: boolean;
      alter_in_place: boolean;
    } | null;
    need: string | null;
    restore_interrupted: boolean;
  }[];
  system: {
    architecture: string;
    cores: number;
    cpu_quota: string | null;
    memory_limit: number | null;
    python: string;
    django: string;
    granian: string;
    base_image: string;
  } | null;
  tools: {
    name: string;
    path: string;
    state: "ok" | "missing" | "failed" | "unfit";
    version: string | null;
    sha256: string | null;
    capabilities: string[];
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
  qr_side: number;
  qr_path: string;
};

export type UndoReport = {
  schema_version: number;
  job: number;
  restored: string[];
  removed: string[];
  skipped: string[];
  undone: boolean;
};

export type UploadInfo = {
  schema_version: number;
  upload: string;
  purpose: string;
  name: string;
  length: number;
  offset: number;
  complete: boolean;
  result: Record<string, string> | null;
};

export type UserSecretList = {
  schema_version: number;
  user: string;
  secrets: {
    name: string;
    state: "missing" | "stored" | "unreadable" | "unused";
    with_login: boolean;
    login: string | null;
    changed: string | null;
  }[];
  next: string | null;
};

export type UserSecretReport = {
  schema_version: number;
  user: string;
  secret: {
    name: string;
    state: "missing" | "stored" | "unreadable" | "unused";
    with_login: boolean;
    login: string | null;
    changed: string | null;
  };
  changed: boolean;
};

export type VerifyReport = {
  schema_version: number;
  name: string;
  files: number;
  problems: string[];
  signer: string | null;
  own_key: boolean;
};

export type WebhookDetails = {
  schema_version: number;
  webhook: {
    name: string;
    url: string;
    events: string[];
    created: string;
    without_tls: boolean;
    waiting: number;
    failed: number;
    last_delivered: string | null;
  };
  deliveries: {
    id: string;
    event: string;
    created: string;
    attempts: number;
    state: "waiting" | "delivered" | "failed";
    status: number | null;
    next_try: string | null;
  }[];
};

export type WebhookList = {
  schema_version: number;
  webhooks: {
    name: string;
    url: string;
    events: string[];
    created: string;
    without_tls: boolean;
    waiting: number;
    failed: number;
    last_delivered: string | null;
  }[];
  next: string | null;
  offer: {
    events: string[];
  };
};

export type WebhookReport = {
  schema_version: number;
  webhook: {
    name: string;
    url: string;
    events: string[];
    created: string;
    without_tls: boolean;
    waiting: number;
    failed: number;
    last_delivered: string | null;
  };
  changed: boolean;
  secret: string | null;
  delivery: string | null;
};

export type Workbench = {
  schema_version: number;
  tokens: {
    name: string;
    light: string;
    dark: string | null;
  }[];
  contrasts: {
    foreground: string;
    background: string;
    scheme: "light" | "dark";
    ratio: number;
    minimum: number;
    front: string;
    back: string;
    sufficient: boolean;
  }[];
};

// --- Inputs, checked as the server checks them ----------------------------------

export const activityInput = z.object({
  after: z.string().optional(),
});
export type ActivityInput = z.infer<typeof activityInput>;

export const approveJobInput = z.object({
  job: z.number().int().min(0),
  request: z.string(),
  input: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ApproveJobInput = z.infer<typeof approveJobInput>;

export const archiveFileInput = z.object({
  path: z.string(),
  dry_run: z.boolean().optional(),
});
export type ArchiveFileInput = z.infer<typeof archiveFileInput>;

export const backupInput = z.object({
  dry_run: z.boolean().optional(),
});
export type BackupInput = z.infer<typeof backupInput>;

export const checkFileInput = z.object({
  path: z.string(),
});
export type CheckFileInput = z.infer<typeof checkFileInput>;

export const confirmationInput = z.object({
  password: z.string().min(1),
});
export type ConfirmationInput = z.infer<typeof confirmationInput>;

export const contJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
});
export type ContJobInput = z.infer<typeof contJobInput>;

export const delAccessInput = z.object({
  name: z.string(),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelAccessInput = z.infer<typeof delAccessInput>;

export const delConnectionInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelConnectionInput = z.infer<typeof delConnectionInput>;

export const delExclusionInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelExclusionInput = z.infer<typeof delExclusionInput>;

export const delLayoutInput = z.object({
  dashboard: z.string(),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type DelLayoutInput = z.infer<typeof delLayoutInput>;

export const delRoleInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelRoleInput = z.infer<typeof delRoleInput>;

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

export const delUserSecretInput = z.object({
  name: z.string(),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelUserSecretInput = z.infer<typeof delUserSecretInput>;

export const delWebhookInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type DelWebhookInput = z.infer<typeof delWebhookInput>;

export const dirAccessInput = z.object({
  user: z.string().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirAccessInput = z.infer<typeof dirAccessInput>;

export const dirAuditInput = z.object({
  command: z.string().optional(),
  user: z.string().optional(),
  via: z.enum(["cli", "web", "api", "mcp", "schedule"]).optional(),
  access: z.string().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirAuditInput = z.infer<typeof dirAuditInput>;

export const dirBackupInput = z.object({
  reverse: z.boolean().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirBackupInput = z.infer<typeof dirBackupInput>;

export const dirChecksumRunInput = z.object({
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirChecksumRunInput = z.infer<typeof dirChecksumRunInput>;

export const dirConnectionInput = z.object({
  need: z.string().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirConnectionInput = z.infer<typeof dirConnectionInput>;

export const dirEventInput = z.object({
  level: z.enum(["info", "warning", "error", "critical"]).optional(),
  event: z.string().optional(),
  error_id: z.string().optional(),
  since: z.string().optional(),
  until: z.string().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirEventInput = z.infer<typeof dirEventInput>;

export const dirExclusionInput = z.object({
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirExclusionInput = z.infer<typeof dirExclusionInput>;

export const dirFileInput = z.object({
  path: z.string(),
  sort: z.enum(["name", "date", "size"]).optional(),
  reverse: z.boolean().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirFileInput = z.infer<typeof dirFileInput>;

export const dirJobInput = z.object({
  status: z.enum(["queued", "waiting", "running", "interrupted", "stopped", "failed", "finished"]).optional(),
  schedule: z.string().optional(),
  reverse: z.boolean().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
  ended_after: z.string().optional(),
  ended_before: z.string().optional(),
});
export type DirJobInput = z.infer<typeof dirJobInput>;

export const dirMetricInput = z.object({
  name: z.enum(["request", "sqlite_commit", "sqlite_retry", "cache_wait", "cache_refused", "web_vital"]).optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirMetricInput = z.infer<typeof dirMetricInput>;

export const dirRoleInput = z.object({
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirRoleInput = z.infer<typeof dirRoleInput>;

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

export const dirUserSecretInput = z.object({
  user: z.string().optional(),
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirUserSecretInput = z.infer<typeof dirUserSecretInput>;

export const dirWebhookInput = z.object({
  limit: z.number().int().min(0).max(1000).optional(),
  after: z.string().optional(),
});
export type DirWebhookInput = z.infer<typeof dirWebhookInput>;

export const editConnectionInput = z.object({
  name: z.string(),
  url: z.string().optional(),
  auth: z.enum(["none", "bearer", "header", "basic", "password", "key"]).optional(),
  header: z.string().optional(),
  timeout: z.number().int().min(0).optional(),
  host_key: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type EditConnectionInput = z.infer<typeof editConnectionInput>;

export const editConnectionSecretInput = z.object({
  name: z.string(),
  secret: z.string().min(1),
  dry_run: z.boolean().optional(),
});
export type EditConnectionSecretInput = z.infer<typeof editConnectionSecretInput>;

export const editLayoutInput = z.object({
  dashboard: z.string(),
  places: z.string(),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type EditLayoutInput = z.infer<typeof editLayoutInput>;

export const editPasswordInput = z.object({
  user: z.string().optional(),
  password: z.string().min(1),
  dry_run: z.boolean().optional(),
});
export type EditPasswordInput = z.infer<typeof editPasswordInput>;

export const editRoleInput = z.object({
  name: z.string(),
  allow: z.string().optional(),
  deny: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type EditRoleInput = z.infer<typeof editRoleInput>;

export const editScheduleInput = z.object({
  name: z.string(),
  when: z.string().optional(),
  command: z.string().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type EditScheduleInput = z.infer<typeof editScheduleInput>;

export const editTwoFactorInput = z.object({
  code: z.string(),
  dry_run: z.boolean().optional(),
});
export type EditTwoFactorInput = z.infer<typeof editTwoFactorInput>;

export const editUserInput = z.object({
  name: z.string(),
  role: z.string(),
  dry_run: z.boolean().optional(),
});
export type EditUserInput = z.infer<typeof editUserInput>;

export const editUserSecretInput = z.object({
  name: z.string(),
  login: z.string().optional(),
  secret: z.string().min(1),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type EditUserSecretInput = z.infer<typeof editUserSecretInput>;

export const errorsInput = z.object({
  errors: z.array(z.object({ kind: z.enum(["vue", "error", "rejection"]), message: z.string(), stack: z.string(), page: z.string() }).strict()).max(5),
});
export type ErrorsInput = z.infer<typeof errorsInput>;

export const eventsInput = z.object({
  after: z.number().int().min(0).optional(),
  limit: z.number().int().min(0).max(1000).optional(),
});
export type EventsInput = z.infer<typeof eventsInput>;

export const exportAccessInput = z.object({
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportAccessInput = z.infer<typeof exportAccessInput>;

export const exportAuditInput = z.object({
  command: z.string().optional(),
  user: z.string().optional(),
  via: z.enum(["cli", "web", "api", "mcp", "schedule"]).optional(),
  access: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportAuditInput = z.infer<typeof exportAuditInput>;

export const exportBackupInput = z.object({
  reverse: z.boolean().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportBackupInput = z.infer<typeof exportBackupInput>;

export const exportChecksumRunInput = z.object({
  dry_run: z.boolean().optional(),
});
export type ExportChecksumRunInput = z.infer<typeof exportChecksumRunInput>;

export const exportConnectionInput = z.object({
  need: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportConnectionInput = z.infer<typeof exportConnectionInput>;

export const exportEventInput = z.object({
  level: z.enum(["info", "warning", "error", "critical"]).optional(),
  event: z.string().optional(),
  error_id: z.string().optional(),
  since: z.string().optional(),
  until: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportEventInput = z.infer<typeof exportEventInput>;

export const exportExclusionInput = z.object({
  dry_run: z.boolean().optional(),
});
export type ExportExclusionInput = z.infer<typeof exportExclusionInput>;

export const exportFileInput = z.object({
  path: z.string(),
  sort: z.enum(["name", "date", "size"]).optional(),
  reverse: z.boolean().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportFileInput = z.infer<typeof exportFileInput>;

export const exportJobInput = z.object({
  status: z.enum(["queued", "waiting", "running", "interrupted", "stopped", "failed", "finished"]).optional(),
  schedule: z.string().optional(),
  reverse: z.boolean().optional(),
  ended_after: z.string().optional(),
  ended_before: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportJobInput = z.infer<typeof exportJobInput>;

export const exportMetricInput = z.object({
  name: z.enum(["request", "sqlite_commit", "sqlite_retry", "cache_wait", "cache_refused", "web_vital"]).optional(),
  dry_run: z.boolean().optional(),
});
export type ExportMetricInput = z.infer<typeof exportMetricInput>;

export const exportPreferenceInput = z.object({
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportPreferenceInput = z.infer<typeof exportPreferenceInput>;

export const exportRoleInput = z.object({
  dry_run: z.boolean().optional(),
});
export type ExportRoleInput = z.infer<typeof exportRoleInput>;

export const exportScheduleInput = z.object({
  dry_run: z.boolean().optional(),
});
export type ExportScheduleInput = z.infer<typeof exportScheduleInput>;

export const exportSettingInput = z.object({
  scope: z.enum(["system", "role", "user"]).optional(),
  name: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportSettingInput = z.infer<typeof exportSettingInput>;

export const exportUserInput = z.object({
  dry_run: z.boolean().optional(),
});
export type ExportUserInput = z.infer<typeof exportUserInput>;

export const exportUserSecretInput = z.object({
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type ExportUserSecretInput = z.infer<typeof exportUserSecretInput>;

export const exportWebhookInput = z.object({
  dry_run: z.boolean().optional(),
});
export type ExportWebhookInput = z.infer<typeof exportWebhookInput>;

export const holdScheduleInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
});
export type HoldScheduleInput = z.infer<typeof holdScheduleInput>;

export const importPreferenceInput = z.object({
  name: z.string(),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type ImportPreferenceInput = z.infer<typeof importPreferenceInput>;

export const importSettingInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type ImportSettingInput = z.infer<typeof importSettingInput>;

export const jobInput = z.object({
  job: z.number().int().min(0),
});
export type JobInput = z.infer<typeof jobInput>;

export const jobOutputInput = z.object({
  job: z.number().int().min(0),
  after: z.number().int().min(0).optional(),
  limit: z.number().int().min(0).max(1000).optional(),
});
export type JobOutputInput = z.infer<typeof jobOutputInput>;

export const migrateExternalInput = z.object({
  dry_run: z.boolean().optional(),
});
export type MigrateExternalInput = z.infer<typeof migrateExternalInput>;

export const newAccessInput = z.object({
  name: z.string(),
  kind: z.enum(["token", "client"]).optional(),
  role: z.string(),
  days: z.number().int().min(0).optional(),
  never: z.boolean().optional(),
  user: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type NewAccessInput = z.infer<typeof newAccessInput>;

export const newConnectionInput = z.object({
  name: z.string(),
  need: z.string(),
  url: z.string(),
  auth: z.enum(["none", "bearer", "header", "basic", "password", "key"]).optional(),
  header: z.string().optional(),
  timeout: z.number().int().min(0).optional(),
  dry_run: z.boolean().optional(),
});
export type NewConnectionInput = z.infer<typeof newConnectionInput>;

export const newExclusionInput = z.object({
  name: z.string(),
  pattern: z.string(),
  dry_run: z.boolean().optional(),
});
export type NewExclusionInput = z.infer<typeof newExclusionInput>;

export const newRoleInput = z.object({
  name: z.string(),
  like: z.string().optional(),
  allow: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type NewRoleInput = z.infer<typeof newRoleInput>;

export const newScheduleInput = z.object({
  name: z.string(),
  when: z.string(),
  command: z.string(),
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
  role: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type NewUserInput = z.infer<typeof newUserInput>;

export const newWebhookInput = z.object({
  name: z.string(),
  url: z.string(),
  events: z.string(),
  dry_run: z.boolean().optional(),
});
export type NewWebhookInput = z.infer<typeof newWebhookInput>;

export const rejectJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
});
export type RejectJobInput = z.infer<typeof rejectJobInput>;

export const renRoleInput = z.object({
  name: z.string(),
  new_name: z.string(),
  dry_run: z.boolean().optional(),
});
export type RenRoleInput = z.infer<typeof renRoleInput>;

export const restoreInput = z.object({
  name: z.string().optional(),
  from_: z.string().optional(),
  signed_by: z.string().optional(),
  internal_only: z.boolean().optional(),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type RestoreInput = z.infer<typeof restoreInput>;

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

export const runWebhookInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
});
export type RunWebhookInput = z.infer<typeof runWebhookInput>;

export const setReadInput = z.object({
  key: z.string().optional(),
  user: z.string().optional(),
  role: z.string().optional(),
});
export type SetReadInput = z.infer<typeof setReadInput>;

export const setInput = z.object({
  key: z.string().optional(),
  value: z.string().optional(),
  reset: z.boolean().optional(),
  user: z.string().optional(),
  role: z.string().optional(),
  dry_run: z.boolean().optional(),
});
export type SetInput = z.infer<typeof setInput>;

export const setupInput = z.object({
  code: z.string().optional(),
  username: z.string(),
  password: z.string().min(1),
});
export type SetupInput = z.infer<typeof setupInput>;

export const setupCheckInput = z.object({
  username: z.string().optional(),
  password: z.string().min(1).optional(),
});
export type SetupCheckInput = z.infer<typeof setupCheckInput>;

export const setupCodeInput = z.object({
  code: z.string(),
});
export type SetupCodeInput = z.infer<typeof setupCodeInput>;

export const setupPreviewInput = z.object({
  code: z.string().optional(),
  upload: z.string(),
});
export type SetupPreviewInput = z.infer<typeof setupPreviewInput>;

export const setupRestoreInput = z.object({
  code: z.string().optional(),
  backup: z.string().optional(),
  upload: z.string().optional(),
  signed_by: z.string().optional(),
  internal_only: z.boolean().optional(),
});
export type SetupRestoreInput = z.infer<typeof setupRestoreInput>;

export const setupRestoredInput = z.object({
  job: z.number().int().min(0),
});
export type SetupRestoredInput = z.infer<typeof setupRestoredInput>;

export const setupUploadInfoInput = z.object({
  upload: z.string(),
});
export type SetupUploadInfoInput = z.infer<typeof setupUploadInfoInput>;

export const signInInput = z.object({
  username: z.string(),
  password: z.string().min(1),
  next: z.string().optional(),
});
export type SignInInput = z.infer<typeof signInInput>;

export const signInCodeInput = z.object({
  code: z.string(),
});
export type SignInCodeInput = z.infer<typeof signInCodeInput>;

export const signInEnrollInput = z.object({
  code: z.string(),
});
export type SignInEnrollInput = z.infer<typeof signInEnrollInput>;

export const stopJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
});
export type StopJobInput = z.infer<typeof stopJobInput>;

export const typeConnectionInput = z.object({
  name: z.string(),
});
export type TypeConnectionInput = z.infer<typeof typeConnectionInput>;

export const typeErrorInput = z.object({
  error_id: z.string(),
});
export type TypeErrorInput = z.infer<typeof typeErrorInput>;

export const typeFileInput = z.object({
  path: z.string(),
});
export type TypeFileInput = z.infer<typeof typeFileInput>;

export const typeJobInput = z.object({
  job: z.number().int().min(0),
  output: z.boolean().optional(),
});
export type TypeJobInput = z.infer<typeof typeJobInput>;

export const typeLayoutInput = z.object({
  user: z.string().optional(),
});
export type TypeLayoutInput = z.infer<typeof typeLayoutInput>;

export const typeRoleInput = z.object({
  name: z.string(),
});
export type TypeRoleInput = z.infer<typeof typeRoleInput>;

export const typeWebhookInput = z.object({
  name: z.string(),
});
export type TypeWebhookInput = z.infer<typeof typeWebhookInput>;

export const undoJobInput = z.object({
  job: z.number().int().min(0),
  dry_run: z.boolean().optional(),
  confirm: z.boolean().optional(),
});
export type UndoJobInput = z.infer<typeof undoJobInput>;

export const unholdScheduleInput = z.object({
  name: z.string(),
  dry_run: z.boolean().optional(),
});
export type UnholdScheduleInput = z.infer<typeof unholdScheduleInput>;

export const uploadInfoInput = z.object({
  upload: z.string(),
});
export type UploadInfoInput = z.infer<typeof uploadInfoInput>;

export const verifyInput = z.object({
  name: z.string(),
});
export type VerifyInput = z.infer<typeof verifyInput>;

export const vitalsInput = z.object({
  vitals: z.array(z.object({ name: z.enum(["CLS", "FCP", "INP", "LCP", "TTFB"]), value: z.number().min(0).max(3600000.0), rating: z.enum(["good", "needs-improvement", "poor"]) }).strict()).max(20),
});
export type VitalsInput = z.infer<typeof vitalsInput>;

// --- Calls ---------------------------------------------------------------------

/** this document (`openapi`) */
export function openapi(options?: CallOptions): Promise<Record<string, unknown>> {
  return api.call("GET", "/api/openapi.json", {}, options);
}

/** the program and what it is built with (`about`) */
export function about(options?: CallOptions): Promise<About> {
  return api.call("GET", "/api/v1/about", {}, options);
}

/** the program's last day, minute by minute (`activity`) */
export function activity(
  input: ActivityInput = {},
  options?: CallOptions,
): Promise<ActivityList> {
  return api.call("GET", "/api/v1/activity", input, options);
}

/** approve a job that waits (`approve job`) */
export function approveJob(
  input: ApproveJobInput,
  options?: CallOptions,
): Promise<JobSummary> {
  return api.call("POST", "/api/v1/approve/job", input, options);
}

/** move a file into the archive, once approved (`archive file`) */
export function archiveFile(
  input: ArchiveFileInput,
  options?: CallOptions,
): Promise<FileArchived | JobQueued> {
  return api.call("POST", "/api/v1/archive/file", input, options);
}

/** back up the program's data (`backup`) */
export function backup(
  input: BackupInput = {},
  options?: CallOptions,
): Promise<BackupReport | JobQueued> {
  return api.call("POST", "/api/v1/backup", input, options);
}

/** check that a file is still the original (`check file`) */
export function checkFile(
  input: CheckFileInput,
  options?: CallOptions,
): Promise<JobQueued> {
  return api.call("POST", "/api/v1/check/file", input, options);
}

/** confirm the signed-in user's password (`confirmation`) */
export function confirmation(
  input: ConfirmationInput,
  options?: CallOptions,
): Promise<void> {
  return api.call("POST", "/api/v1/confirmation", input, options);
}

/** continue a job (`cont job`) */
export function contJob(
  input: ContJobInput,
  options?: CallOptions,
): Promise<JobReport | JobQueued> {
  return api.call("POST", "/api/v1/cont/job", input, options);
}

/** revoke an access from outside (`del access`) */
export function delAccess(
  input: DelAccessInput,
  options?: CallOptions,
): Promise<AccessReport> {
  return api.call("DELETE", "/api/v1/del/access", input, options);
}

/** forget where a service is and its secret (`del connection`) */
export function delConnection(
  input: DelConnectionInput,
  options?: CallOptions,
): Promise<ConnectionReport> {
  return api.call("DELETE", "/api/v1/del/connection", input, options);
}

/** delete an exclusion (`del exclusion`) */
export function delExclusion(
  input: DelExclusionInput,
  options?: CallOptions,
): Promise<ExclusionReport> {
  return api.call("DELETE", "/api/v1/del/exclusion", input, options);
}

/** put the tiles of a dashboard in their order again (`del layout`) */
export function delLayout(
  input: DelLayoutInput,
  options?: CallOptions,
): Promise<LayoutReport> {
  return api.call("DELETE", "/api/v1/del/layout", input, options);
}

/** delete a custom role (`del role`) */
export function delRole(
  input: DelRoleInput,
  options?: CallOptions,
): Promise<RoleReport> {
  return api.call("DELETE", "/api/v1/del/role", input, options);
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

/** delete a user (`del user`) */
export function delUser(
  input: DelUserInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("DELETE", "/api/v1/del/user", input, options);
}

/** remove your access data for a service (`del user-secret`) */
export function delUserSecret(
  input: DelUserSecretInput,
  options?: CallOptions,
): Promise<UserSecretReport> {
  return api.call("DELETE", "/api/v1/del/user-secret", input, options);
}

/** delete a webhook (`del webhook`) */
export function delWebhook(
  input: DelWebhookInput,
  options?: CallOptions,
): Promise<WebhookReport> {
  return api.call("DELETE", "/api/v1/del/webhook", input, options);
}

/** list the accesses from outside (`dir access`) */
export function dirAccess(
  input: DirAccessInput = {},
  options?: CallOptions,
): Promise<AccessList> {
  return api.call("GET", "/api/v1/dir/access", input, options);
}

/** list the audit log (`dir audit`) */
export function dirAudit(
  input: DirAuditInput = {},
  options?: CallOptions,
): Promise<AuditList> {
  return api.call("GET", "/api/v1/dir/audit", input, options);
}

/** list the backups (`dir backup`) */
export function dirBackup(
  input: DirBackupInput = {},
  options?: CallOptions,
): Promise<BackupList> {
  return api.call("GET", "/api/v1/dir/backup", input, options);
}

/** list the kept runs of run checksum (`dir checksum-run`) */
export function dirChecksumRun(
  input: DirChecksumRunInput = {},
  options?: CallOptions,
): Promise<ChecksumRunList> {
  return api.call("GET", "/api/v1/dir/checksum-run", input, options);
}

/** list the services the program calls (`dir connection`) */
export function dirConnection(
  input: DirConnectionInput = {},
  options?: CallOptions,
): Promise<ConnectionList> {
  return api.call("GET", "/api/v1/dir/connection", input, options);
}

/** list the event table (`dir event`) */
export function dirEvent(
  input: DirEventInput = {},
  options?: CallOptions,
): Promise<EventList> {
  return api.call("GET", "/api/v1/dir/event", input, options);
}

/** list the exclusions of run checksum (`dir exclusion`) */
export function dirExclusion(
  input: DirExclusionInput = {},
  options?: CallOptions,
): Promise<ExclusionList> {
  return api.call("GET", "/api/v1/dir/exclusion", input, options);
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

/** list the counted metrics (`dir metric`) */
export function dirMetric(
  input: DirMetricInput = {},
  options?: CallOptions,
): Promise<MetricList> {
  return api.call("GET", "/api/v1/dir/metric", input, options);
}

/** list the roles (`dir role`) */
export function dirRole(
  input: DirRoleInput = {},
  options?: CallOptions,
): Promise<RoleList> {
  return api.call("GET", "/api/v1/dir/role", input, options);
}

/** list the schedules (`dir schedule`) */
export function dirSchedule(
  input: DirScheduleInput = {},
  options?: CallOptions,
): Promise<ScheduleList> {
  return api.call("GET", "/api/v1/dir/schedule", input, options);
}

/** list the users (`dir user`) */
export function dirUser(
  input: DirUserInput = {},
  options?: CallOptions,
): Promise<AccountList> {
  return api.call("GET", "/api/v1/dir/user", input, options);
}

/** list what you stored to sign in elsewhere (`dir user-secret`) */
export function dirUserSecret(
  input: DirUserSecretInput = {},
  options?: CallOptions,
): Promise<UserSecretList> {
  return api.call("GET", "/api/v1/dir/user-secret", input, options);
}

/** list the webhooks (`dir webhook`) */
export function dirWebhook(
  input: DirWebhookInput = {},
  options?: CallOptions,
): Promise<WebhookList> {
  return api.call("GET", "/api/v1/dir/webhook", input, options);
}

/** set where a service is and how a call signs in (`edit connection`) */
export function editConnection(
  input: EditConnectionInput,
  options?: CallOptions,
): Promise<ConnectionReport> {
  return api.call("POST", "/api/v1/edit/connection", input, options);
}

/** set the secret of a connection (`edit connection-secret`) */
export function editConnectionSecret(
  input: EditConnectionSecretInput,
  options?: CallOptions,
): Promise<ConnectionReport> {
  return api.call("POST", "/api/v1/edit/connection-secret", input, options);
}

/** set where the tiles of a dashboard stand (`edit layout`) */
export function editLayout(
  input: EditLayoutInput,
  options?: CallOptions,
): Promise<LayoutReport> {
  return api.call("POST", "/api/v1/edit/layout", input, options);
}

/** change a password (`edit password`) */
export function editPassword(
  input: EditPasswordInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("POST", "/api/v1/edit/password", input, options);
}

/** change what a custom role grants (`edit role`) */
export function editRole(
  input: EditRoleInput,
  options?: CallOptions,
): Promise<RoleReport> {
  return api.call("POST", "/api/v1/edit/role", input, options);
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

/** give a user another role (`edit user`) */
export function editUser(
  input: EditUserInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("POST", "/api/v1/edit/user", input, options);
}

/** store or replace your access data for a service (`edit user-secret`) */
export function editUserSecret(
  input: EditUserSecretInput,
  options?: CallOptions,
): Promise<UserSecretReport> {
  return api.call("POST", "/api/v1/edit/user-secret", input, options);
}

/** report errors of the interface (`errors`) */
export function errors(
  input: ErrorsInput,
  options?: CallOptions,
): Promise<ErrorsLogged> {
  return api.call("POST", "/api/v1/errors", input, options);
}

/** events for polling (`events`) */
export function events(
  input: EventsInput = {},
  options?: CallOptions,
): Promise<PolledEvents> {
  return api.call("GET", "/api/v1/events", input, options);
}

/** export the accesses as CSV (`export access`) */
export function exportAccess(
  input: ExportAccessInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/access", input, options);
}

/** export the audit log as CSV (`export audit`) */
export function exportAudit(
  input: ExportAuditInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/audit", input, options);
}

/** export the backups as CSV (`export backup`) */
export function exportBackup(
  input: ExportBackupInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/backup", input, options);
}

/** export the kept checksum runs as CSV (`export checksum-run`) */
export function exportChecksumRun(
  input: ExportChecksumRunInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/checksum-run", input, options);
}

/** export the connections as CSV (`export connection`) */
export function exportConnection(
  input: ExportConnectionInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/connection", input, options);
}

/** export the event table as CSV (`export event`) */
export function exportEvent(
  input: ExportEventInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/event", input, options);
}

/** export the exclusions as CSV (`export exclusion`) */
export function exportExclusion(
  input: ExportExclusionInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/exclusion", input, options);
}

/** export the files of a folder as CSV (`export file`) */
export function exportFile(
  input: ExportFileInput,
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/file", input, options);
}

/** export the jobs as CSV (`export job`) */
export function exportJob(
  input: ExportJobInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/job", input, options);
}

/** export the counted series of /metrics as CSV (`export metric`) */
export function exportMetric(
  input: ExportMetricInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/metric", input, options);
}

/** export the preferences of a user (`export preference`) */
export function exportPreference(
  input: ExportPreferenceInput = {},
  options?: CallOptions,
): Promise<PreferencesExport> {
  return api.call("POST", "/api/v1/export/preference", input, options);
}

/** export the roles as CSV (`export role`) */
export function exportRole(
  input: ExportRoleInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/role", input, options);
}

/** export the schedules as CSV (`export schedule`) */
export function exportSchedule(
  input: ExportScheduleInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/schedule", input, options);
}

/** write the settings as a JSON document (`export setting`) */
export function exportSetting(
  input: ExportSettingInput = {},
  options?: CallOptions,
): Promise<SettingsExport> {
  return api.call("POST", "/api/v1/export/setting", input, options);
}

/** export the users as CSV (`export user`) */
export function exportUser(
  input: ExportUserInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/user", input, options);
}

/** export the list of your access data as CSV (`export user-secret`) */
export function exportUserSecret(
  input: ExportUserSecretInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/user-secret", input, options);
}

/** export the webhooks as CSV (`export webhook`) */
export function exportWebhook(
  input: ExportWebhookInput = {},
  options?: CallOptions,
): Promise<ExportReport | JobQueued> {
  return api.call("POST", "/api/v1/export/webhook", input, options);
}

/** check whether the program is healthy (`health`) */
export function health(options?: CallOptions): Promise<HealthReport> {
  return api.call("GET", "/api/v1/health", {}, options);
}

/** hold a schedule back (`hold schedule`) */
export function holdSchedule(
  input: HoldScheduleInput,
  options?: CallOptions,
): Promise<ScheduleReport> {
  return api.call("POST", "/api/v1/hold/schedule", input, options);
}

/** take over the preferences of a JSON document (`import preference`) */
export function importPreference(
  input: ImportPreferenceInput,
  options?: CallOptions,
): Promise<SettingsImport> {
  return api.call("POST", "/api/v1/import/preference", input, options);
}

/** take over the settings of a JSON document (`import setting`) */
export function importSetting(
  input: ImportSettingInput,
  options?: CallOptions,
): Promise<SettingsImport> {
  return api.call("POST", "/api/v1/import/setting", input, options);
}

/** a job and its result (`job`) */
export function job(
  input: JobInput,
  options?: CallOptions,
): Promise<JobStatus> {
  const { job, ...query } = input;
  return api.call("GET", `/api/v1/jobs/${encodeURIComponent(String(job))}`, query, options);
}

/** what a job's process wrote (`job_output`) */
export function jobOutput(
  input: JobOutputInput,
  options?: CallOptions,
): Promise<JobOutput> {
  const { job, ...query } = input;
  return api.call("GET", `/api/v1/jobs/${encodeURIComponent(String(job))}/output`, query, options);
}

/** migrate the external database (`migrate external`) */
export function migrateExternal(
  input: MigrateExternalInput = {},
  options?: CallOptions,
): Promise<ExternalMigrationReport> {
  return api.call("POST", "/api/v1/migrate/external", input, options);
}

/** create an access from outside (`new access`) */
export function newAccess(
  input: NewAccessInput,
  options?: CallOptions,
): Promise<AccessReport> {
  return api.call("POST", "/api/v1/new/access", input, options);
}

/** create a named connection for a multiple need (`new connection`) */
export function newConnection(
  input: NewConnectionInput,
  options?: CallOptions,
): Promise<ConnectionReport> {
  return api.call("POST", "/api/v1/new/connection", input, options);
}

/** leave files out of run checksum (`new exclusion`) */
export function newExclusion(
  input: NewExclusionInput,
  options?: CallOptions,
): Promise<ExclusionReport> {
  return api.call("POST", "/api/v1/new/exclusion", input, options);
}

/** create a custom role (`new role`) */
export function newRole(
  input: NewRoleInput,
  options?: CallOptions,
): Promise<RoleReport> {
  return api.call("POST", "/api/v1/new/role", input, options);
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

/** create a user (`new user`) */
export function newUser(
  input: NewUserInput,
  options?: CallOptions,
): Promise<AccountReport> {
  return api.call("POST", "/api/v1/new/user", input, options);
}

/** create a webhook (`new webhook`) */
export function newWebhook(
  input: NewWebhookInput,
  options?: CallOptions,
): Promise<WebhookReport> {
  return api.call("POST", "/api/v1/new/webhook", input, options);
}

/** reject a job that waits (`reject job`) */
export function rejectJob(
  input: RejectJobInput,
  options?: CallOptions,
): Promise<JobSummary> {
  return api.call("POST", "/api/v1/reject/job", input, options);
}

/** rename a custom role (`ren role`) */
export function renRole(
  input: RenRoleInput,
  options?: CallOptions,
): Promise<RoleReport> {
  return api.call("POST", "/api/v1/ren/role", input, options);
}

/** restore a backup (`restore`) */
export function restore(
  input: RestoreInput = {},
  options?: CallOptions,
): Promise<RestoreReport | JobQueued> {
  return api.call("POST", "/api/v1/restore", input, options);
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

/** send a test event to a webhook (`run webhook`) */
export function runWebhook(
  input: RunWebhookInput,
  options?: CallOptions,
): Promise<WebhookReport> {
  return api.call("POST", "/api/v1/run/webhook", input, options);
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

/** the settings users change (`settings_definition`) */
export function settingsDefinition(options?: CallOptions): Promise<SettingsDefinition> {
  return api.call("GET", "/api/v1/settings/definition", {}, options);
}

/** create the first account (`setup`) */
export function setup(
  input: SetupInput,
  options?: CallOptions,
): Promise<SignInStep> {
  return api.call("POST", "/api/v1/setup", input, options);
}

/** check the first account's password (`setup_check`) */
export function setupCheck(
  input: SetupCheckInput = {},
  options?: CallOptions,
): Promise<PasswordCheck> {
  return api.call("POST", "/api/v1/setup/check", input, options);
}

/** check the one-time code (`setup_code`) */
export function setupCode(
  input: SetupCodeInput,
  options?: CallOptions,
): Promise<void> {
  return api.call("POST", "/api/v1/setup/code", input, options);
}

/** preview an uploaded backup (`setup_preview`) */
export function setupPreview(
  input: SetupPreviewInput,
  options?: CallOptions,
): Promise<SetupPreview> {
  return api.call("POST", "/api/v1/setup/preview", input, options);
}

/** restore a backup instead (`setup_restore`) */
export function setupRestore(
  input: SetupRestoreInput = {},
  options?: CallOptions,
): Promise<JobQueued> {
  return api.call("POST", "/api/v1/setup/restore", input, options);
}

/** how the restore of the setup goes (`setup_restored`) */
export function setupRestored(
  input: SetupRestoredInput,
  options?: CallOptions,
): Promise<RestoreState> {
  const { job, ...query } = input;
  return api.call("GET", `/api/v1/setup/restore/${encodeURIComponent(String(job))}`, query, options);
}

/** an upload and its result (`setup_upload_info`) */
export function setupUploadInfo(
  input: SetupUploadInfoInput,
  options?: CallOptions,
): Promise<UploadInfo> {
  const { upload, ...query } = input;
  return api.call("GET", `/api/v1/setup/uploads/${encodeURIComponent(String(upload))}`, query, options);
}

/** sign in with name and password (`sign_in`) */
export function signIn(
  input: SignInInput,
  options?: CallOptions,
): Promise<SignInStep> {
  return api.call("POST", "/api/v1/sign-in", input, options);
}

/** sign in with the second factor (`sign_in_code`) */
export function signInCode(
  input: SignInCodeInput,
  options?: CallOptions,
): Promise<SignInStep> {
  return api.call("POST", "/api/v1/sign-in/code", input, options);
}

/** switch on the second factor at the sign-in (`sign_in_enroll`) */
export function signInEnroll(
  input: SignInEnrollInput,
  options?: CallOptions,
): Promise<SignInStep> {
  return api.call("POST", "/api/v1/sign-in/enroll", input, options);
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

/** show a connection and ask its service now (`type connection`) */
export function typeConnection(
  input: TypeConnectionInput,
  options?: CallOptions,
): Promise<ConnectionCheck> {
  return api.call("GET", "/api/v1/type/connection", input, options);
}

/** show one error with its traceback (`type error`) */
export function typeError(
  input: TypeErrorInput,
  options?: CallOptions,
): Promise<ErrorDetails> {
  return api.call("GET", "/api/v1/type/error", input, options);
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

/** show where the tiles of the dashboards stand (`type layout`) */
export function typeLayout(
  input: TypeLayoutInput = {},
  options?: CallOptions,
): Promise<LayoutReport> {
  return api.call("GET", "/api/v1/type/layout", input, options);
}

/** show a role (`type role`) */
export function typeRole(
  input: TypeRoleInput,
  options?: CallOptions,
): Promise<RoleReport> {
  return api.call("GET", "/api/v1/type/role", input, options);
}

/** show a webhook and its newest deliveries (`type webhook`) */
export function typeWebhook(
  input: TypeWebhookInput,
  options?: CallOptions,
): Promise<WebhookDetails> {
  return api.call("GET", "/api/v1/type/webhook", input, options);
}

/** undo the changes of a job (`undo job`) */
export function undoJob(
  input: UndoJobInput,
  options?: CallOptions,
): Promise<UndoReport | JobQueued> {
  return api.call("POST", "/api/v1/undo/job", input, options);
}

/** let a held schedule run again (`unhold schedule`) */
export function unholdSchedule(
  input: UnholdScheduleInput,
  options?: CallOptions,
): Promise<ScheduleReport> {
  return api.call("POST", "/api/v1/unhold/schedule", input, options);
}

/** an upload and its result (`upload_info`) */
export function uploadInfo(
  input: UploadInfoInput,
  options?: CallOptions,
): Promise<UploadInfo> {
  const { upload, ...query } = input;
  return api.call("GET", `/api/v1/uploads/${encodeURIComponent(String(upload))}`, query, options);
}

/** check a backup (`verify`) */
export function verify(
  input: VerifyInput,
  options?: CallOptions,
): Promise<JobQueued> {
  return api.call("POST", "/api/v1/verify", input, options);
}

/** report the Core Web Vitals (`vitals`) */
export function vitals(
  input: VitalsInput,
  options?: CallOptions,
): Promise<void> {
  return api.call("POST", "/api/v1/vitals", input, options);
}

/** the design tokens and contrasts for the workbench (`workbench`) */
export function workbench(options?: CallOptions): Promise<Workbench> {
  return api.call("GET", "/api/v1/workbench", {}, options);
}

// --- Query keys of Pinia Colada, for the reading calls ----------------------------

export const keys = {
  openapi: () => ["api", "openapi"] as const,
  about: () => ["api", "about"] as const,
  activity: (input: ActivityInput = {}) =>
    ["api", "activity", input] as const,
  dirAccess: (input: DirAccessInput = {}) =>
    ["api", "dir_access", input] as const,
  dirAudit: (input: DirAuditInput = {}) =>
    ["api", "dir_audit", input] as const,
  dirBackup: (input: DirBackupInput = {}) =>
    ["api", "dir_backup", input] as const,
  dirChecksumRun: (input: DirChecksumRunInput = {}) =>
    ["api", "dir_checksum-run", input] as const,
  dirConnection: (input: DirConnectionInput = {}) =>
    ["api", "dir_connection", input] as const,
  dirEvent: (input: DirEventInput = {}) =>
    ["api", "dir_event", input] as const,
  dirExclusion: (input: DirExclusionInput = {}) =>
    ["api", "dir_exclusion", input] as const,
  dirFile: (input: DirFileInput) =>
    ["api", "dir_file", input] as const,
  dirJob: (input: DirJobInput = {}) =>
    ["api", "dir_job", input] as const,
  dirMetric: (input: DirMetricInput = {}) =>
    ["api", "dir_metric", input] as const,
  dirRole: (input: DirRoleInput = {}) =>
    ["api", "dir_role", input] as const,
  dirSchedule: (input: DirScheduleInput = {}) =>
    ["api", "dir_schedule", input] as const,
  dirUser: (input: DirUserInput = {}) =>
    ["api", "dir_user", input] as const,
  dirUserSecret: (input: DirUserSecretInput = {}) =>
    ["api", "dir_user-secret", input] as const,
  dirWebhook: (input: DirWebhookInput = {}) =>
    ["api", "dir_webhook", input] as const,
  events: (input: EventsInput = {}) =>
    ["api", "events", input] as const,
  health: () => ["api", "health"] as const,
  job: (input: JobInput) =>
    ["api", "job", input] as const,
  jobOutput: (input: JobOutputInput) =>
    ["api", "job_output", input] as const,
  session: () => ["api", "session"] as const,
  setRead: (input: SetReadInput = {}) =>
    ["api", "set_read", input] as const,
  settingsDefinition: () => ["api", "settings_definition"] as const,
  setupRestored: (input: SetupRestoredInput) =>
    ["api", "setup_restored", input] as const,
  setupUploadInfo: (input: SetupUploadInfoInput) =>
    ["api", "setup_upload_info", input] as const,
  status: () => ["api", "status"] as const,
  texts: () => ["api", "texts"] as const,
  typeConnection: (input: TypeConnectionInput) =>
    ["api", "type_connection", input] as const,
  typeError: (input: TypeErrorInput) =>
    ["api", "type_error", input] as const,
  typeFile: (input: TypeFileInput) =>
    ["api", "type_file", input] as const,
  typeJob: (input: TypeJobInput) =>
    ["api", "type_job", input] as const,
  typeLayout: (input: TypeLayoutInput = {}) =>
    ["api", "type_layout", input] as const,
  typeRole: (input: TypeRoleInput) =>
    ["api", "type_role", input] as const,
  typeWebhook: (input: TypeWebhookInput) =>
    ["api", "type_webhook", input] as const,
  uploadInfo: (input: UploadInfoInput) =>
    ["api", "upload_info", input] as const,
  workbench: () => ["api", "workbench"] as const,
} as const;

// --- What the catalog says of each command, for the interface -----------------------

export interface CommandInfo {
  /** The command's name, as the CLI writes it. */
  command: string;
  level: "read" | "operate" | "admin";
  /** Who may run it (UI-04): its role, every account for itself, or `admin`. */
  grant: "role" | "own" | "manage";
  /** Changing or deleting: the interface shows the dry run first (UI-07). */
  confirm: boolean;
  /** Runs only after a fresh confirmation of the signed-in user's password (SEC-09). */
  reauthenticate: boolean;
  /** Sends `If-Match` with the version of the record (UI-08). */
  versioned: boolean;
  /** Runs as a job; the answer is `202` with its number. */
  queued: boolean;
  /** A schedule may run it (DAT-16). */
  schedulable: boolean;
  /** Its options as a command line writes them, with the values of a choice. */
  options: readonly { name: string; choices: readonly string[] }[];
}

export const commands = {
  approveJob: {
    command: "approve job",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--request", choices: [] }, { name: "--input", choices: [] }],
  },
  archiveFile: {
    command: "archive file",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  backup: {
    command: "backup",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: true,
    options: [],
  },
  checkFile: {
    command: "check file",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  contJob: {
    command: "cont job",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  delAccess: {
    command: "del access",
    level: "read",
    grant: "own",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  delConnection: {
    command: "del connection",
    level: "admin",
    grant: "role",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  delExclusion: {
    command: "del exclusion",
    level: "operate",
    grant: "role",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  delLayout: {
    command: "del layout",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  delRole: {
    command: "del role",
    level: "admin",
    grant: "manage",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  delSchedule: {
    command: "del schedule",
    level: "operate",
    grant: "role",
    confirm: true,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [],
  },
  delTwoFactor: {
    command: "del two-factor",
    level: "read",
    grant: "own",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  delUser: {
    command: "del user",
    level: "admin",
    grant: "manage",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  delUserSecret: {
    command: "del user-secret",
    level: "read",
    grant: "own",
    confirm: true,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  delWebhook: {
    command: "del webhook",
    level: "admin",
    grant: "role",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  dirAccess: {
    command: "dir access",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirAudit: {
    command: "dir audit",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--command", choices: [] }, { name: "--user", choices: [] }, { name: "--via", choices: ["cli", "web", "api", "mcp", "schedule"] }, { name: "--access", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirBackup: {
    command: "dir backup",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--reverse", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirChecksumRun: {
    command: "dir checksum-run",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirConnection: {
    command: "dir connection",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--need", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirEvent: {
    command: "dir event",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--level", choices: ["info", "warning", "error", "critical"] }, { name: "--event", choices: [] }, { name: "--error-id", choices: [] }, { name: "--since", choices: [] }, { name: "--until", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirExclusion: {
    command: "dir exclusion",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirFile: {
    command: "dir file",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--sort", choices: ["name", "date", "size"] }, { name: "--reverse", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirJob: {
    command: "dir job",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--status", choices: ["queued", "waiting", "running", "interrupted", "stopped", "failed", "finished"] }, { name: "--schedule", choices: [] }, { name: "--reverse", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }, { name: "--ended-after", choices: [] }, { name: "--ended-before", choices: [] }],
  },
  dirMetric: {
    command: "dir metric",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--name", choices: ["request", "sqlite_commit", "sqlite_retry", "cache_wait", "cache_refused", "web_vital"] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirRole: {
    command: "dir role",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirSchedule: {
    command: "dir schedule",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirUser: {
    command: "dir user",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirUserSecret: {
    command: "dir user-secret",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }, { name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  dirWebhook: {
    command: "dir webhook",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--limit", choices: [] }, { name: "--after", choices: [] }],
  },
  editConnection: {
    command: "edit connection",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--url", choices: [] }, { name: "--auth", choices: ["none", "bearer", "header", "basic", "password", "key"] }, { name: "--header", choices: [] }, { name: "--timeout", choices: [] }, { name: "--host-key", choices: [] }],
  },
  editConnectionSecret: {
    command: "edit connection-secret",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  editLayout: {
    command: "edit layout",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  editPassword: {
    command: "edit password",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  editRole: {
    command: "edit role",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--allow", choices: [] }, { name: "--deny", choices: [] }],
  },
  editSchedule: {
    command: "edit schedule",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [{ name: "--when", choices: [] }, { name: "--command", choices: [] }],
  },
  editTwoFactor: {
    command: "edit two-factor",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--code", choices: [] }],
  },
  editUser: {
    command: "edit user",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--role", choices: [] }],
  },
  editUserSecret: {
    command: "edit user-secret",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--login", choices: [] }, { name: "--user", choices: [] }],
  },
  exportAccess: {
    command: "export access",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  exportAudit: {
    command: "export audit",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--command", choices: [] }, { name: "--user", choices: [] }, { name: "--via", choices: ["cli", "web", "api", "mcp", "schedule"] }, { name: "--access", choices: [] }],
  },
  exportBackup: {
    command: "export backup",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--reverse", choices: [] }],
  },
  exportChecksumRun: {
    command: "export checksum-run",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  exportConnection: {
    command: "export connection",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--need", choices: [] }],
  },
  exportEvent: {
    command: "export event",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--level", choices: ["info", "warning", "error", "critical"] }, { name: "--event", choices: [] }, { name: "--error-id", choices: [] }, { name: "--since", choices: [] }, { name: "--until", choices: [] }],
  },
  exportExclusion: {
    command: "export exclusion",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  exportFile: {
    command: "export file",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--sort", choices: ["name", "date", "size"] }, { name: "--reverse", choices: [] }],
  },
  exportJob: {
    command: "export job",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--status", choices: ["queued", "waiting", "running", "interrupted", "stopped", "failed", "finished"] }, { name: "--schedule", choices: [] }, { name: "--reverse", choices: [] }, { name: "--ended-after", choices: [] }, { name: "--ended-before", choices: [] }],
  },
  exportMetric: {
    command: "export metric",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--name", choices: ["request", "sqlite_commit", "sqlite_retry", "cache_wait", "cache_refused", "web_vital"] }],
  },
  exportPreference: {
    command: "export preference",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  exportRole: {
    command: "export role",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  exportSchedule: {
    command: "export schedule",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  exportSetting: {
    command: "export setting",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--scope", choices: ["system", "role", "user"] }, { name: "--name", choices: [] }],
  },
  exportUser: {
    command: "export user",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  exportUserSecret: {
    command: "export user-secret",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  exportWebhook: {
    command: "export webhook",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  health: {
    command: "health",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  holdSchedule: {
    command: "hold schedule",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [],
  },
  importPreference: {
    command: "import preference",
    level: "read",
    grant: "own",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  importSetting: {
    command: "import setting",
    level: "admin",
    grant: "manage",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  migrateExternal: {
    command: "migrate external",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  newAccess: {
    command: "new access",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--kind", choices: ["token", "client"] }, { name: "--role", choices: [] }, { name: "--days", choices: [] }, { name: "--never", choices: [] }, { name: "--user", choices: [] }],
  },
  newConnection: {
    command: "new connection",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--need", choices: [] }, { name: "--url", choices: [] }, { name: "--auth", choices: ["none", "bearer", "header", "basic", "password", "key"] }, { name: "--header", choices: [] }, { name: "--timeout", choices: [] }],
  },
  newExclusion: {
    command: "new exclusion",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  newRole: {
    command: "new role",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--like", choices: [] }, { name: "--allow", choices: [] }],
  },
  newSchedule: {
    command: "new schedule",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--command", choices: [] }],
  },
  newTwoFactor: {
    command: "new two-factor",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  newUser: {
    command: "new user",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--role", choices: [] }],
  },
  newWebhook: {
    command: "new webhook",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--url", choices: [] }, { name: "--events", choices: [] }],
  },
  rejectJob: {
    command: "reject job",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  renRole: {
    command: "ren role",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: true,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  restore: {
    command: "restore",
    level: "admin",
    grant: "manage",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [{ name: "--from", choices: [] }, { name: "--signed-by", choices: [] }, { name: "--internal-only", choices: [] }],
  },
  retryJob: {
    command: "retry job",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  runChecksum: {
    command: "run checksum",
    level: "operate",
    grant: "role",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: true,
    options: [],
  },
  runSchedule: {
    command: "run schedule",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  runWebhook: {
    command: "run webhook",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  setRead: {
    command: "set",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [{ name: "--reset", choices: [] }, { name: "--user", choices: [] }, { name: "--role", choices: [] }],
  },
  set: {
    command: "set",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [{ name: "--reset", choices: [] }, { name: "--user", choices: [] }, { name: "--role", choices: [] }],
  },
  status: {
    command: "status",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  stopJob: {
    command: "stop job",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  typeConnection: {
    command: "type connection",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  typeError: {
    command: "type error",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  typeFile: {
    command: "type file",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  typeJob: {
    command: "type job",
    level: "read",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--output", choices: [] }],
  },
  typeLayout: {
    command: "type layout",
    level: "read",
    grant: "own",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [{ name: "--user", choices: [] }],
  },
  typeRole: {
    command: "type role",
    level: "admin",
    grant: "manage",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  typeWebhook: {
    command: "type webhook",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: false,
    schedulable: false,
    options: [],
  },
  undoJob: {
    command: "undo job",
    level: "operate",
    grant: "role",
    confirm: true,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: false,
    options: [],
  },
  unholdSchedule: {
    command: "unhold schedule",
    level: "operate",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: true,
    queued: false,
    schedulable: false,
    options: [],
  },
  verify: {
    command: "verify",
    level: "admin",
    grant: "role",
    confirm: false,
    reauthenticate: false,
    versioned: false,
    queued: true,
    schedulable: true,
    options: [],
  },
} as const satisfies Record<string, CommandInfo>;
