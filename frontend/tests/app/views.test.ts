// The views of operation (UI-13, DAT-10, DAT-16, BAK-01): the status, the jobs with their output, the schedules with
// their selection fields, the backups; every action through the API as the CLI would call it.

import { CompletionContext } from "@codemirror/autocomplete";
import { EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RestoreReport, ScheduleList, ScheduleReport } from "../../src/api/generated";
import { commands } from "../../src/api/generated";
import { load } from "../../src/app/jobs";
import { commandCompletion, completionFrom, cronOf, timingText } from "../../src/app/schedules";
import {
  ACTIVITY,
  answers,
  BACKUPS,
  DETAILS,
  job,
  MEMBER,
  SCHEDULES,
  STATUS,
  server,
  TEXTS,
} from "../server";
import { enabled, mountApp as mounted, unmountAll } from "./mount";

/** The app at an address, once the view's own calls are answered too. */
async function mountApp(path: string) {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

afterEach(unmountAll);

/** Records the calls of one endpoint and answers each with `body`. */
function recorded(method: "post" | "delete", path: string, body: object) {
  const calls: { body: Record<string, unknown>; query: string; ifMatch: string | null }[] = [];
  server.use(
    http[method](path, async ({ request }) => {
      const url = new URL(request.url);
      const sent = method === "post" ? ((await request.json()) as Record<string, unknown>) : {};
      calls.push({ body: sent, query: url.search, ifMatch: request.headers.get("If-Match") });
      return HttpResponse.json(body);
    }),
  );
  return calls;
}

const button = (wrapper: Awaited<ReturnType<typeof mountApp>>["wrapper"], text: string) =>
  wrapper.findAll("button").find((found) => found.text() === text);

/** A button of the dialog, by its label, once the dialog is open. */
const dialogButton = (label: string) => enabled(".modal button", label);

/** The "Undo" of a message, once the message is there. */
const undoButton = () => enabled(".toast button", "Undo");

const dialogText = () =>
  [...document.querySelectorAll(".modal")].map((modal) => modal.textContent).join(" ");

describe("the status page", () => {
  it("shows the server, the jobs, the last backup and where it went", async () => {
    server.use(answers.jobs([job()]));
    const { wrapper } = await mountApp("/");
    const text = wrapper.text();
    expect(text).toContain("4 of 4 workers, up to 32 threads each, 9 threads now");
    expect(text).toContain("Emergency mode");
    expect(text).toContain("off");
    expect(text).toContain("Job 7: scan");
    expect(text).toContain("aquarium-2026-10-29T02-00-00Z.tar.gz");
    expect(text).toContain("/data/backups");
    expect(text).toContain("sound"); // its last check, from the file cache
    expect(text).toContain("3f2a 91bc 0d4e 77a1"); // the signing key's fingerprint, to note down
    // How the file gateway reaches /data and what it can do there; /config is no area of it.
    expect(text).toContain(
      "9,000 MB free, writable · mounted share: folders, atomic rename, range reads, free space, file times",
    );
    expect(text).toContain("5,000 MB free, writable");
    expect(text).not.toContain("5,000 MB free, writable ·");
  });

  it("says of a remote storage when its server does not answer, and when it does not tell its free space", async () => {
    const files = {
      reach: "remote" as const,
      folders: true,
      atomic_rename: true,
      server_side_copy: false,
      range_reads: true,
      free_space: false,
      set_times: false,
    };
    server.use(
      answers.status({
        ...STATUS,
        volumes: [
          { name: "scans", path: "/data/scans", free_bytes: 0, writable: true, files },
          { name: "nas", path: "/data/nas", free_bytes: null, writable: false, files },
          {
            name: "box",
            path: "/data/box",
            free_bytes: 2_000_000_000,
            writable: true,
            files: { ...files, free_space: true },
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const text = wrapper.text();
    expect(text).toContain("free space not told, writable");
    expect(text).toContain("not reachable, NOT writable");
    expect(text).toContain("2,000 MB free, writable");
    expect(text).toContain("remote storage: folders, atomic rename, range reads, free space");
  });

  it("names the stage of the emergency mode, and leaves the shared disk of the backups to their page", async () => {
    server.use(
      answers.status({ ...STATUS, same_device: true, server: { ...STATUS.server, stage: 2 } }),
      answers.backups({ ...BACKUPS, same_device: true }),
    );
    const { wrapper, router } = await mountApp("/");
    expect(wrapper.find(".badge.bg-warning-lt").text()).toBe("stage 2");
    expect(wrapper.text()).not.toContain("on the same disk as /config");
    await router.push({ name: "backups" });
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain(
        "/data, which holds the backups, is on the same disk as /config",
      ),
    );
  });

  it("names a deleted user's cleanups still due, and leaves the name out for who is no administrator", async () => {
    server.use(
      answers.status({
        ...STATUS,
        cleanups_due: [
          { user: "ben", cleanups: ["example.exclusions", "example.files"] },
          { user: null, cleanups: ["example.files"] },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const alerts = wrapper.findAll(".alert-warning").map((alert) => alert.text());
    expect(alerts).toContainEqual(
      expect.stringContaining(
        "Cleanup still due for the deleted user ben: example.exclusions, example.files.",
      ),
    );
    expect(alerts).toContainEqual(
      expect.stringContaining("Cleanup still due for a deleted user: example.files."),
    );
  });

  it("shows how the program runs: the caps with their source, the stewards, shared memory and the watcher", async () => {
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#operation-title").element.closest(".card");
    const text = card?.textContent ?? "";
    expect(text).toContain("at most 3 (WEB_MAX_WORKERS)"); // aquarium:part worker-limit
    expect(text).toContain("at most 8 at a time (the program's limit)");
    expect(text).toContain("at most 51 requests at once");
    expect(text).toContain("at most 12 requests at once");
    expect(text).toContain("2 MB of 1,074 MB");
    expect(text).toContain("8 MB, 120 entries, at most 512 MB"); // aquarium:part rack-cache
    expect(text).toContain("0 changes waiting, 0 failed"); // aquarium:variant reef
    expect(text).toContain("7 processes");
  });

  it("leaves out what nobody measured, and names the cores as the source without a cap", async () => {
    server.use(
      answers.status({
        ...STATUS,
        server: {
          ...STATUS.server,
          workers_ceiling: null, // aquarium:part worker-limit
          workers_most: 4,
          watched: null,
          scribe_queue: null, // aquarium:variant reef
        },
      }),
    );
    const { wrapper } = await mountApp("/");
    const text = wrapper.find("#operation-title").element.closest(".card")?.textContent ?? "";
    expect(text).toContain("at most 4 (one per core)");
    expect(text).not.toContain("Watcher");
    expect(text).not.toContain("Scribe"); // aquarium:variant reef
  });

  it("shows no placeholder right after the start: what is not counted or measured yet stays out", async () => {
    server.use(
      answers.status({
        ...STATUS,
        volumes: [
          { name: "config", path: "/config", free_bytes: null, writable: false, files: null },
        ],
        server: {
          ...STATUS.server,
          threads: null,
          caches_used: null,
          caches_budget: null,
          // aquarium:begin part rack-cache
          rack_most: null,
          cache_entries: null,
          // aquarium:end part rack-cache
          shm_size: null,
          shm_used: null,
        },
      }),
    );
    const { wrapper } = await mountApp("/");
    const text = wrapper.text();
    expect(text).not.toContain("?");
    expect(text).toContain("4 of 4 workers, up to 32 threads each");
    expect(text).not.toContain("threads now");
    expect(text).toContain("missing, NOT writable");
    const card = wrapper.find("#operation-title").element.closest(".card")?.textContent ?? "";
    expect(card).toContain("Rack cache8 MB"); // aquarium:part rack-cache
    expect(card).not.toContain("Caches");
    expect(card).not.toContain("/dev/shm");
  });

  // aquarium:begin part rack-cache
  it("shows the rack cache's ceiling without its entries while they cannot be counted", async () => {
    server.use(answers.status({ ...STATUS, server: { ...STATUS.server, cache_entries: null } }));
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#operation-title").element.closest(".card")?.textContent ?? "";
    expect(card).toContain("8 MB, at most 512 MB");
    expect(card).not.toContain("entries");
  });

  it("names one entry of the rack cache in the singular", async () => {
    server.use(answers.status({ ...STATUS, server: { ...STATUS.server, cache_entries: 1 } }));
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#operation-title").element.closest(".card")?.textContent ?? "";
    expect(card).toContain("8 MB, 1 entry, at most 512 MB");
  });
  // aquarium:end part rack-cache

  it("shows the connections to services outside the program only when there are any", async () => {
    const { wrapper } = await mountApp("/");
    expect(wrapper.find("#connections-title").exists()).toBe(false);
  });

  it("lists the external programs with their state only when the program has any", async () => {
    const { wrapper } = await mountApp("/");
    expect(wrapper.find("#tools-title").exists()).toBe(false);
    unmountAll();
    const tool = { path: "/usr/bin/x", sha256: "ab12", capabilities: [] };
    server.use(
      answers.status({
        ...STATUS,
        tools: [
          { ...tool, name: "exiftool", state: "ok", version: "13.25" },
          { ...tool, name: "ffmpeg", state: "missing", version: null, sha256: null },
          { ...tool, name: "jq", state: "unfit", version: "1.5" },
          { ...tool, name: "magick", state: "failed", version: null },
        ],
      }),
    );
    const listed = (await mountApp("/")).wrapper.find("#tools-title").element.closest(".card");
    const rows = [...(listed?.querySelectorAll("li") ?? [])].map((row) => [
      ...[...row.querySelectorAll(":scope > span")].map((part) => part.textContent?.trim()),
      row.querySelector(".badge")?.className.match(/bg-(\w+)-lt/)?.[1],
    ]);
    expect(rows).toEqual([
      ["exiftool", "13.25", "ready", "success"],
      ["ffmpeg", "missing", "danger"],
      ["jq", "1.5", "does not fit", "warning"],
      ["magick", "does not answer", "danger"],
    ]);
  });

  // aquarium:begin block external-db
  it("names the external database and how fast it answered", async () => {
    server.use(
      answers.status({
        ...STATUS,
        connections: [
          {
            name: "external_db",
            need: null,
            target: "/external-db/photos.sqlite",
            configured: true,
            reachable: true,
            seconds: 0.0042,
            migrations: "current",
            restore_interrupted: false,
            capabilities: {
              dialect: "sqlite",
              transactional_ddl: true,
              migration_lock: true,
              backup: true,
              alter_in_place: true,
            },
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#connections-title").element.closest(".card");
    expect(card?.textContent).toContain("External database");
    expect(card?.textContent).toContain("/external-db/photos.sqlite");
    expect(card?.querySelector(".badge.bg-success-lt")?.textContent).toContain("reachable, 4 ms");
    expect(card?.textContent).toContain(
      "sqlite: transactional DDL, migration lock, backup, columns altered in place",
    );
  });

  it("marks a connection that does not answer", async () => {
    server.use(
      answers.status({
        ...STATUS,
        connections: [
          {
            name: "external_db",
            need: null,
            target: "/external-db/photos.sqlite",
            configured: true,
            reachable: false,
            seconds: null,
            migrations: null,
            restore_interrupted: false,
            capabilities: null,
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#connections-title").element.closest(".card");
    expect(card?.querySelector(".badge.bg-danger-lt")?.textContent).toContain("not reachable");
  });

  it("warns when the tables of the external database lack migrations", async () => {
    server.use(
      answers.status({
        ...STATUS,
        connections: [
          {
            name: "external_db",
            need: null,
            target: "/external-db/photos.sqlite",
            configured: true,
            reachable: true,
            seconds: 0.003,
            migrations: "outdated",
            restore_interrupted: false,
            capabilities: null,
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#connections-title").element.closest(".card");
    expect(card?.querySelector(".badge.bg-warning-lt")?.textContent).toContain(
      "lacks migrations: migrate external",
    );
    expect(card?.querySelector(".badge.bg-success-lt")).toBeNull();
  });

  it("says when a restore of the external database ended halfway", async () => {
    server.use(
      answers.status({
        ...STATUS,
        connections: [
          {
            name: "external_db",
            need: null,
            target: "aquarium on db:3306",
            configured: true,
            reachable: true,
            seconds: 0.003,
            migrations: null,
            restore_interrupted: true,
            capabilities: null,
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#connections-title").element.closest(".card");
    expect(card?.querySelector(".badge.bg-warning-lt")?.textContent).toContain("restore a backup");
  });

  it("says when the program has no external database", async () => {
    server.use(
      answers.status({
        ...STATUS,
        connections: [
          {
            name: "external_db",
            need: null,
            target: null,
            configured: false,
            reachable: null,
            seconds: null,
            migrations: null,
            restore_interrupted: false,
            capabilities: null,
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#connections-title").element.closest(".card");
    expect(card?.textContent).toContain("none set up");
    expect(card?.querySelector("code")).toBeNull();
  });
  // aquarium:end block external-db

  it("names a multiple-need instance with its need label and instance name", async () => {
    server.use(
      answers.texts({
        ...TEXTS,
        texts: { ...TEXTS.texts, "status.connection_name.weather": "Weather" },
      }),
      answers.status({
        ...STATUS,
        connections: [
          {
            name: "station_b",
            need: "weather",
            target: "https://feed.station-b.example/",
            configured: true,
            reachable: true,
            seconds: 0.015,
            migrations: null,
            restore_interrupted: false,
            capabilities: null,
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/");
    const card = wrapper.find("#connections-title").element.closest(".card");
    expect(card?.textContent).toContain("station_b (Weather)");
    expect(card?.querySelector(".badge.bg-success-lt")?.textContent).toContain("reachable, 15 ms");
  });

  it("shows an empty state, not a blank space, when no job runs", async () => {
    const { wrapper } = await mountApp("/");
    expect(wrapper.find(".empty .empty-title").text()).toBe("No job runs or waits.");
  });

  it("shows no backup to other accounts", async () => {
    server.use(answers.session(MEMBER));
    const { wrapper } = await mountApp("/");
    expect(wrapper.text()).not.toContain("Last backup");
  });
});

describe("the jobs", () => {
  it("are filtered by the address and stopped where the account may", async () => {
    const asked: string[] = [];
    server.use(
      http.get("/api/v1/dir/job", ({ request }) => {
        asked.push(new URL(request.url).search);
        return HttpResponse.json({ schema_version: 1, jobs: [job()], next: null });
      }),
    );
    const stops = recorded("post", "/api/v1/stop/job", {
      ...job({ state: "running" }),
      schema_version: 1,
    });
    const { wrapper } = await mountApp("/jobs?state=running");
    // The list's own call; the timeline on the page asks for jobs too.
    const list = asked.filter((search) => new URLSearchParams(search).get("limit") === "100");
    expect(list.at(-1)).toContain("status=running");
    expect(wrapper.find("h1.page-title").text()).toBe("Jobs");
    // Done, skipped and failed items are handled: 4 of 10.
    expect(wrapper.find('[aria-label="4 of 10 items"]').exists()).toBe(true);
    await button(wrapper, "Stop")?.trigger("click");
    await flushPromises();
    expect(stops.map((call) => call.body)).toEqual([{ job: 7 }]);
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("Job 7 stops after the items it is working on."),
    );
  });

  it("draw the day up to the last measurement, asked for once the measurements answered", async () => {
    const days: string[] = [];
    let answer = () => {};
    const measured = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get("/api/v1/activity", async () => {
        await measured;
        return HttpResponse.json(ACTIVITY);
      }),
      http.get("/api/v1/dir/job", ({ request }) => {
        const since = new URL(request.url).searchParams.get("ended_after");
        if (since !== null) {
          days.push(since);
        }
        return HttpResponse.json({ schema_version: 1, jobs: [], next: null });
      }),
    );
    await mountApp("/jobs");
    await vi.dynamicImportSettled(); // the timeline comes in a chunk of its own
    await flushPromises();
    expect(days).toEqual([]); // not first by the browser's clock
    answer();
    await vi.waitFor(() => expect(days).toHaveLength(1));
    const last = Date.parse(ACTIVITY.samples.at(-1)?.at ?? "");
    expect(days).toEqual([new Date(last - 24 * 3_600_000).toISOString()]);
  });

  it("offer nothing to change on another account's job", async () => {
    server.use(answers.session(MEMBER), answers.jobs([job({ actor: "ada" })]));
    const { wrapper } = await mountApp("/jobs");
    expect(button(wrapper, "Stop")).toBeUndefined();
  });
});

describe("one job", () => {
  it("shows its arguments, failed items and the output of its process", async () => {
    const { wrapper } = await mountApp("/jobs/7");
    const text = wrapper.text();
    expect(text).toContain("Job 7: scan");
    expect(text).toContain("/data/photos");
    expect(text).toContain("/data/photos/a.jpg");
    expect(wrapper.find("[role=log]").exists()).toBe(true);
  });

  it("says when the output is another account's or gone", async () => {
    server.use(
      http.get("/api/v1/jobs/:job/output", () =>
        HttpResponse.json(
          {
            schema_version: 1,
            error: { message: "Not allowed.", exit_code: 5, error_id: null, argument: null },
          },
          { status: 403 },
        ),
      ),
    );
    const { wrapper } = await mountApp("/jobs/7");
    expect(wrapper.text()).toContain(
      "Only the user who started the job and administrators see its output.",
    );
    unmountAll();
    server.use(
      answers.output({ schema_version: 1, lines: [], last: 0, dropped: 0, removed: true }),
    );
    const again = await mountApp("/jobs/7");
    expect(again.wrapper.text()).toContain("The output is no longer kept.");
  });

  it("is repeated where items failed", async () => {
    server.use(answers.job({ ...DETAILS, job: job({ state: "failed" }) }));
    const retries = recorded("post", "/api/v1/retry/job", { schema_version: 1, job: 7 });
    const { wrapper } = await mountApp("/jobs/7");
    await button(wrapper, "Repeat the failed items")?.trigger("click");
    await flushPromises();
    expect(retries.map((call) => call.body)).toEqual([{ job: 7 }]);
  });
});

describe("the schedules", () => {
  const report = (changes: Partial<ScheduleReport> = {}): ScheduleReport => ({
    schema_version: 1,
    schedule: SCHEDULES.schedules[0] as ScheduleReport["schedule"],
    changed: true,
    removed: false,
    job: null,
    preview: [],
    before: null,
    ...changes,
  });

  it("say when each runs in words", async () => {
    const { wrapper } = await mountApp("/schedules");
    expect(wrapper.text()).toContain("daily at 03:00");
    expect(wrapper.text()).toContain("Preset by the program");
  });

  it("tell a preset entry from one made at the terminal and from one an account made", async () => {
    const backup = SCHEDULES.schedules[0] as ScheduleList["schedules"][number];
    server.use(
      answers.schedules({
        ...SCHEDULES,
        schedules: [
          backup,
          { ...backup, name: "nightly", preset: false },
          { ...backup, name: "weekly", preset: false, owner: "anna" },
        ],
      }),
    );
    const { wrapper } = await mountApp("/schedules");
    const text = wrapper.text();
    expect(text.match(/Preset by the program/g)).toHaveLength(1);
    expect(text).toContain("Made at the terminal");
    expect(text).toContain("Made by anna");
  });

  it("are made with the selection fields, which write the cron string", async () => {
    const calls = recorded("post", "/api/v1/new/schedule", report());
    const { wrapper } = await mountApp("/schedules");
    await button(wrapper, "New schedule")?.trigger("click");
    await wrapper.get("input[id$=-name]").setValue("nightly");
    // The command line is the one-line code editor, which comes with the form.
    await flushPromises();
    await vi.dynamicImportSettled();
    await flushPromises();
    EditorView.findFromDOM(wrapper.get(".cm-editor").element as HTMLElement)?.dispatch({
      changes: { from: 0, insert: "backup" },
    });
    await wrapper.get("select[id$=-every]").setValue("week");
    await wrapper.get("select[id$=-weekday]").setValue("5");
    await wrapper.get("input[id$=-time]").setValue("22:15");
    expect(wrapper.text()).toContain("weekly on Friday at 22:15");
    await wrapper.get("form.card").trigger("submit");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls.map((call) => call.body)).toEqual([
      { name: "nightly", command: "backup", when: "15 22 * * 5", dry_run: true },
      { name: "nightly", command: "backup", when: "15 22 * * 5" },
    ]);
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The schedule backup was made."),
    );
  });

  it("are deleted after a confirmation, with the version they were read at", async () => {
    const calls = recorded("delete", "/api/v1/del/schedule", report({ removed: true }));
    const { wrapper } = await mountApp("/schedules");
    await button(wrapper, "Delete")?.trigger("click");
    await flushPromises();
    expect(calls.map((call) => call.query)).toEqual(["?name=backup&dry_run=true"]);
    (await dialogButton("Delete")).click();
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls.map((call) => [call.query, call.ifMatch])).toEqual([
      ["?name=backup&dry_run=true", '"2"'],
      ["?name=backup&confirm=true", '"2"'],
    ]);
  });

  it("are held, and the message offers to let them run again at the version the change left", async () => {
    const switched = {
      ...SCHEDULES.schedules[0],
      held: true,
      version: 3,
    } as ScheduleReport["schedule"];
    const held = recorded("post", "/api/v1/hold/schedule", report({ schedule: switched }));
    const unheld = recorded(
      "post",
      "/api/v1/unhold/schedule",
      report({ schedule: { ...switched, held: false } }),
    );
    const { wrapper } = await mountApp("/schedules");
    await wrapper.get("input[type=checkbox]").setValue(false);
    const undo = await undoButton();
    expect(document.body.textContent).toContain("The schedule backup is held.");
    undo.click();
    await vi.waitFor(() => expect(unheld).toHaveLength(1));
    expect([...held, ...unheld].map((call) => [call.body, call.ifMatch])).toEqual([
      [{ name: "backup" }, '"2"'],
      [{ name: "backup" }, '"3"'],
    ]);
  });

  it("write and read the fields as the server does", () => {
    const t = (key: string, params: Record<string, string | number> = {}) =>
      `${key}:${Object.values(params).join(",")}`;
    expect(
      cronOf({ every: "minutes", count: 15, minute: null, hour: null, weekday: null, day: null }),
    ).toBe("*/15 * * * *");
    expect(
      cronOf({ every: "hours", count: 1, minute: 5, hour: null, weekday: null, day: null }),
    ).toBe("5 * * * *");
    expect(
      cronOf({ every: "month", count: null, minute: 0, hour: 4, weekday: null, day: 31 }),
    ).toBe("0 4 31 * *");
    expect(
      cronOf(
        { every: "custom", count: null, minute: null, hour: null, weekday: null, day: null },
        " 1 2 3 4 5 ",
      ),
    ).toBe("1 2 3 4 5");
    expect(
      timingText(
        t,
        { every: "minutes", count: 1, minute: null, hour: null, weekday: null, day: null },
        "* * * * *",
      ),
    ).toMatch(/^schedules\.timing\.minute:/);
  });
});

describe("the backups", () => {
  it("are made, verified and restored after the preview and the confirmation", async () => {
    const made = recorded("post", "/api/v1/backup", { schema_version: 1, job: 11 });
    const preview: RestoreReport = {
      schema_version: 1,
      name: "aquarium-2026-10-29T02-00-00Z.tar.gz",
      version: "1.2.3",
      created: "2026-10-29T02:00:00+00:00",
      files: ["core.sqlite"],
      replaced: ["core.sqlite"],
      safety_backup: null,
      restored: false,
      signer: "3f2a 91bc",
      other_key: false,
      confirm_key: false,
      external: false,
      external_database: null,
      external_tables: [],
      external_missing: false,
      checks: [],
    };
    const restores: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/restore", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        restores.push(body);
        return body.dry_run === true
          ? HttpResponse.json(preview)
          : HttpResponse.json({ schema_version: 1, job: 12 }, { status: 202 });
      }),
    );
    const { wrapper } = await mountApp("/backups");
    expect(wrapper.text()).toContain("sound"); // the last check, without reading the archive
    expect(wrapper.text()).toContain("another key"); // signed by another key than this installation's
    await button(wrapper, "Back up now")?.trigger("click");
    await flushPromises();
    expect(made.map((call) => call.body)).toEqual([{}]);
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The backup runs as job 11."),
    );
    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() => expect(dialogText()).toContain("replaces core.sqlite"));
    (await dialogButton("Restore now")).click();
    await vi.waitFor(() => expect(restores).toHaveLength(2));
    expect(restores).toEqual([
      { name: preview.name, dry_run: true },
      { name: preview.name, confirm: true },
    ]);
  });

  it("with the external database offer to leave it as it is, and only then", async () => {
    const preview: RestoreReport = {
      schema_version: 1,
      name: "aquarium-2026-10-29T02-00-00Z.tar.gz",
      version: "1.2.3",
      created: "2026-10-29T02:00:00+00:00",
      files: ["core.sqlite"],
      replaced: [],
      safety_backup: null,
      restored: false,
      signer: "3f2a 91bc",
      other_key: false,
      confirm_key: false,
      external: true,
      external_database: "/external-db/photos.sqlite",
      external_tables: ["ledger", "note"],
      external_missing: false,
      checks: [],
    };
    const restores: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/restore", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        restores.push(body);
        return body.dry_run === true
          ? HttpResponse.json(preview)
          : HttpResponse.json({ schema_version: 1, job: 12 }, { status: 202 });
      }),
    );
    const option = () => document.querySelector<HTMLInputElement>(".modal input[type=checkbox]");
    const { wrapper } = await mountApp("/backups");
    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() =>
      expect(dialogText()).toContain(
        "replaces the external database /external-db/photos.sqlite: 2 tables",
      ),
    );
    expect(dialogText()).toContain("leave the external database as it is");
    (await dialogButton("Restore now")).click();
    await vi.waitFor(() => expect(restores).toHaveLength(2));
    expect(restores[1]).toEqual({ name: preview.name, confirm: true }); // both parts by default

    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() => expect(option()).not.toBeNull());
    option()?.click();
    (await dialogButton("Restore now")).click();
    await vi.waitFor(() => expect(restores).toHaveLength(4));
    expect(restores[3]).toEqual({ name: preview.name, confirm: true, internal_only: true });

    preview.external = false;
    preview.external_database = null;
    preview.external_tables = [];
    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() =>
      expect(dialogText()).toContain("A backup of the current state is made first."),
    );
    expect(option()).toBeNull(); // no such part: nothing to leave out
    expect(dialogText()).not.toContain("external database");
    (await dialogButton("Cancel")).click();
  });

  it("without a database set up here say that only /config comes back, and restore just that", async () => {
    const preview: RestoreReport = {
      schema_version: 1,
      name: "aquarium-2026-10-29T02-00-00Z.tar.gz",
      version: "1.2.3",
      created: "2026-10-29T02:00:00+00:00",
      files: ["core.sqlite"],
      replaced: [],
      safety_backup: null,
      restored: false,
      signer: "3f2a 91bc",
      other_key: false,
      confirm_key: false,
      external: true,
      external_database: null,
      external_tables: [],
      external_missing: true,
      checks: [],
    };
    const restores: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/restore", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        restores.push(body);
        return body.dry_run === true
          ? HttpResponse.json(preview)
          : HttpResponse.json({ schema_version: 1, job: 12 }, { status: 202 });
      }),
    );
    const { wrapper } = await mountApp("/backups");
    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() =>
      expect(dialogText()).toContain("none is set up here: only the data on /config is restored"),
    );
    expect(dialogText()).not.toContain("stays as it is");
    // No choice to offer: there is nothing else this restore could do.
    expect(document.querySelector(".modal input[type=checkbox]")).toBeNull();
    (await dialogButton("Restore now")).click();
    await vi.waitFor(() => expect(restores).toHaveLength(2));
    expect(restores).toEqual([
      { name: preview.name, dry_run: true },
      { name: preview.name, confirm: true, internal_only: true },
    ]);
  });

  it("with strict, show another key's fingerprint in the preview, and the confirmation confirms it", async () => {
    const preview: RestoreReport = {
      schema_version: 1,
      name: "aquarium-2026-10-29T02-00-00Z.tar.gz",
      version: "1.2.3",
      created: "2026-10-29T02:00:00+00:00",
      files: ["core.sqlite"],
      replaced: [],
      safety_backup: null,
      restored: false,
      signer: "3f2a 91bc",
      other_key: true,
      confirm_key: true,
      external: false,
      external_database: null,
      external_tables: [],
      external_missing: false,
      checks: [],
    };
    const restores: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/restore", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        restores.push(body);
        return body.dry_run === true
          ? HttpResponse.json(preview)
          : HttpResponse.json({ schema_version: 1, job: 12 }, { status: 202 });
      }),
    );
    const { wrapper } = await mountApp("/backups");
    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() => expect(dialogText()).toContain("fingerprint 3f2a 91bc"));
    (await dialogButton("Restore now")).click();
    await vi.waitFor(() => expect(restores).toHaveLength(2));
    expect(restores[1]).toEqual({ name: preview.name, confirm: true, signed_by: "3f2a 91bc" });
  });

  it("with soft, warn about another key and restore without a fingerprint", async () => {
    const preview: RestoreReport = {
      schema_version: 1,
      name: "aquarium-2026-10-29T02-00-00Z.tar.gz",
      version: "1.2.3",
      created: "2026-10-29T02:00:00+00:00",
      files: ["core.sqlite"],
      replaced: [],
      safety_backup: null,
      restored: false,
      signer: "3f2a 91bc",
      other_key: true,
      confirm_key: false,
      external: false,
      external_database: null,
      external_tables: [],
      external_missing: false,
      checks: [],
    };
    const restores: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/restore", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        restores.push(body);
        return body.dry_run === true
          ? HttpResponse.json(preview)
          : HttpResponse.json({ schema_version: 1, job: 12 }, { status: 202 });
      }),
    );
    const { wrapper } = await mountApp("/backups");
    await button(wrapper, "Restore …")?.trigger("click");
    await flushPromises();
    await vi.waitFor(() => expect(dialogText()).toContain("someone may have changed it"));
    (await dialogButton("Restore now")).click();
    await vi.waitFor(() => expect(restores).toHaveLength(2));
    expect(restores[1]).toEqual({ name: preview.name, confirm: true });
  });

  it("wait while another backup operation runs", async () => {
    server.use(answers.jobs([job({ id: 9, command: "verify", task: null })]));
    const { wrapper } = await mountApp("/backups");
    expect(wrapper.text()).toContain("A backup is being verified:");
    expect(button(wrapper, "Back up now")?.attributes("disabled")).toBeDefined();
  });

  it("name what /data holds against the data of the last restore, with a few files", async () => {
    const restore = job({
      id: 12,
      command: "restore",
      task: null,
      state: "finished",
      exit_code: 0,
    });
    const checks: RestoreReport["checks"] = [
      {
        check: "photos",
        checked: 3,
        missing: 1,
        changed: 0,
        unrecorded: 1,
        examples: ["/data/files/a.jpg", "/data/files/new.jpg"],
        command: "check photo",
        error_id: null,
      },
      {
        check: "notes",
        checked: 2,
        missing: 0,
        changed: 0,
        unrecorded: 0,
        examples: [],
        command: "",
        error_id: null,
      },
      {
        check: "scans",
        checked: 0,
        missing: 0,
        changed: 0,
        unrecorded: 0,
        examples: [],
        command: "",
        error_id: "E-1A2B",
      },
    ];
    const older = job({ id: 5, command: "restore", task: null, state: "finished", exit_code: 0 });
    const asked: URLSearchParams[] = [];
    server.use(
      http.get("/api/v1/dir/job", ({ request }) => {
        const params = new URL(request.url).searchParams;
        asked.push(params);
        // Newest first unless `reverse` asks for the oldest; with it, the older restore would come first.
        const ended = params.get("reverse") === "true" ? [older, restore] : [restore, older];
        return HttpResponse.json({
          schema_version: 1,
          jobs: params.get("status") === "finished" ? ended : [],
          next: null,
        });
      }),
      http.get("/api/v1/jobs/:job", ({ params }) =>
        Number(params.job) === restore.id
          ? HttpResponse.json({ ...DETAILS, job: restore, result: { checks } })
          : HttpResponse.json({ ...DETAILS, job: older, result: { checks: [] } }),
      ),
    );
    const { wrapper } = await mountApp("/backups");
    await vi.waitFor(() => expect(wrapper.text()).toContain("photos: /data does not match"));
    expect(wrapper.text()).toContain(
      "1 missing, 0 of another size, 1 not recorded, of 3 recorded files",
    );
    expect(wrapper.findAll(".alert-warning li code").map((code) => code.text())).toEqual([
      "/data/files/a.jpg",
      "/data/files/new.jpg",
    ]);
    expect(wrapper.text()).toContain("check photo <path> reads a file whole");
    expect(wrapper.text()).toContain("scans: the check of /data failed, error ID E-1A2B");
    expect(wrapper.text()).not.toContain("notes:"); // a check that matches says nothing here
    expect(wrapper.text()).not.toContain("A backup is being restored");
    // The newest restore wins, read from the newest ended jobs.
    const finished = asked.filter((params) => params.get("status") === "finished");
    expect(finished.length).toBeGreaterThan(0);
    expect(finished.every((params) => params.get("reverse") !== "true")).toBe(true);
  });

  it("are for administrators only", async () => {
    server.use(answers.session(MEMBER));
    const { router } = await mountApp("/backups");
    expect(router.currentRoute.value.name).toBe("status");
  });
});

describe("what a job uses", () => {
  it("is now while it runs, on average and at the peak once it ended, and nothing before a measurement", () => {
    expect(load(job({ cpu: 85.5, memory: 412_300_000 }))).toEqual({
      text: "jobs.load_now",
      params: { cpu: 86, memory: 412.3 },
    });
    expect(load(job({ state: "finished", cpu: 40, memory: 1_000_000 }))?.text).toBe(
      "jobs.load_ended",
    );
    expect(load(job({ cpu: null, memory: null }))).toBeNull();
  });
});

describe("the completion of a schedule's command line", () => {
  const catalog = [
    { ...commands.backup, schedulable: true, options: [] },
    {
      ...commands.dirAudit,
      command: "dir audit",
      schedulable: true,
      options: [
        { name: "--via", choices: ["cli", "web"] },
        { name: "--limit", choices: [] },
      ],
    },
  ];
  const complete = completionFrom(catalog);
  const at = (text: string, explicit = true) =>
    complete(new CompletionContext(EditorState.create({ doc: text }), text.length, explicit));
  const labels = (text: string) => at(text)?.options.map((option) => option.label);

  it("offers the commands first, then their options not given yet, then an option's choices", () => {
    expect(labels("")).toEqual(["dir audit", "backup"]);
    expect(at("di")?.from).toBe(0);
    expect(labels("dir audit --")).toEqual(["--via", "--limit"]);
    expect(labels("dir audit --via ")).toEqual(["cli", "web"]);
    expect(labels("dir audit --via web --")).toEqual(["--limit"]);
    expect(labels("backup ")).toEqual([]);
  });

  it("waits for a letter unless asked, and only offers what a schedule may run", () => {
    expect(at("dir audit ", false)).toBeNull();
    expect(labels("restore")).toEqual(["dir audit", "backup"]);
    expect(
      commandCompletion(
        new CompletionContext(EditorState.create({ doc: "" }), 0, true),
      )?.options.map((o) => o.label),
    ).toContain("verify");
  });
});
