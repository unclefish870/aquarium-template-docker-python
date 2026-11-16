// The islands outside the app (UI-03): sign-in, setup and signed out show their forms, send them to the API and
// show its answer in place; the start values come from Django's page.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SignInStep } from "../../src/api/generated";
import SetupIsland from "../../src/islands/SetupIsland.vue";
import SignedOutIsland from "../../src/islands/SignedOutIsland.vue";
import SignInIsland from "../../src/islands/SignInIsland.vue";
import { readStart } from "../../src/islands/start";
import UploadZone from "../../src/transfer/UploadZone.vue";
import { server } from "../server";
import { fill, mountIsland, refusal, send, unmountAll } from "./mount";

afterEach(() => {
  unmountAll();
  vi.useRealTimers();
});

const DONE: SignInStep = {
  schema_version: 1,
  step: "done",
  next: "/app/jobs",
  secret: null,
  qr: null,
  recovery_codes: [],
};

describe("the start values", () => {
  it("come from the page's JSON, which no browser runs", () => {
    document.body.innerHTML = `<script id="island-start" type="application/json">{"program": "aquarium"}</script>`;
    expect(readStart(document)).toEqual({ program: "aquarium" });
    document.body.innerHTML = `<script id="island-start" type="application/json">{</script>`;
    expect(readStart(document)).toBeNull();
    document.body.innerHTML = "";
    expect(readStart(document)).toBeNull();
  });
});

describe("the sign-in island", () => {
  it("sends name, password and where it leads, then opens that page", async () => {
    const sent: unknown[] = [];
    server.use(
      http.post("/api/v1/sign-in", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json(DONE);
      }),
    );
    const { wrapper, opened } = await mountIsland(SignInIsland, { next: "/app/jobs" });
    expect(wrapper.find("h1").text()).toBe("Sign in");
    await fill(wrapper, { username: "anna", password: "secret phrase" });
    await send(wrapper, "Sign in");
    expect(sent).toEqual([{ username: "anna", password: "secret phrase", next: "/app/jobs" }]);
    expect(opened).toEqual(["/app/jobs"]);
  });

  it("shows a wrong password above the form and keeps the name", async () => {
    const wrong = refusal(401, "Wrong user name or password.", "password");
    server.use(http.post("/api/v1/sign-in", () => HttpResponse.json(wrong.body, wrong.init)));
    const { wrapper, opened } = await mountIsland(SignInIsland, { next: "/app/" });
    await fill(wrapper, { username: "anna", password: "wrong" });
    await send(wrapper, "Sign in");
    expect(wrapper.find('[role="alert"]').text()).toBe("Wrong user name or password.");
    expect((wrapper.find('input[id$="-username"]').element as HTMLInputElement).value).toBe("anna");
    expect(opened).toEqual([]);
  });

  it("counts the throttle's wait down with the button locked, then frees it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const wait = refusal(429, "Too many wrong passwords.", null, { "Retry-After": "2" });
    server.use(http.post("/api/v1/sign-in", () => HttpResponse.json(wait.body, wait.init)));
    const { wrapper } = await mountIsland(SignInIsland, { next: "/app/" });
    await fill(wrapper, { username: "anna", password: "wrong" });
    await send(wrapper, "Sign in");
    const button = () => wrapper.find('button[type="submit"]').element as HTMLButtonElement;
    expect(wrapper.find(".alert-warning").text()).toContain("Try again in 2 s.");
    expect(button().disabled).toBe(true);
    vi.advanceTimersByTime(1000);
    await flushPromises();
    expect(wrapper.find('.alert-warning [aria-hidden="true"]').text()).toContain(
      "Try again in 1 s.",
    );
    vi.advanceTimersByTime(1000);
    await flushPromises();
    expect(wrapper.find('[role="status"]').text()).toBe("You can try again now.");
    expect(button().disabled).toBe(false);
  });

  it("says when the program cannot be reached", async () => {
    server.use(http.post("/api/v1/sign-in", () => HttpResponse.error()));
    const { wrapper } = await mountIsland(SignInIsland, { next: "/app/" });
    await fill(wrapper, { username: "anna", password: "secret phrase" });
    await send(wrapper, "Sign in");
    expect(wrapper.find('[role="alert"]').text()).toBe(
      "The program cannot be reached. Try again in a moment.",
    );
  });
});

describe("the setup island", () => {
  it("asks for the one-time code first, then for the account, and signs it in", async () => {
    const sent: unknown[] = [];
    server.use(
      http.post("/api/v1/setup/code", () => new HttpResponse(null, { status: 204 })),
      http.post("/api/v1/setup", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ ...DONE, next: "/app/" });
      }),
    );
    const start = {
      mode: "code",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    };
    const { wrapper, opened } = await mountIsland(SetupIsland, start);
    const current = () => wrapper.find('.step-item[aria-current="step"]').text();
    expect(current()).toBe("One-time code");
    await fill(wrapper, { code: " abcd-efgh " });
    await send(wrapper, "Check the code");
    expect(current()).toContain("Administrator");
    expect(document.activeElement?.id).toMatch(/-username$/);
    await fill(wrapper, {
      username: "anna",
      password: "correct horse battery",
      repeat: "correct horse battery",
    });
    await send(wrapper, "Create the user");
    expect(sent).toEqual([
      { code: "abcd-efgh", username: "anna", password: "correct horse battery" },
    ]);
    expect(opened).toEqual(["/app/"]);
  });

  it("shows a wrong code at its field", async () => {
    const wrong = refusal(401, "Wrong one-time code.", "code");
    server.use(http.post("/api/v1/setup/code", () => HttpResponse.json(wrong.body, wrong.init)));
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "code",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    await fill(wrapper, { code: "WRONG" });
    await send(wrapper, "Check the code");
    expect(wrapper.find(".invalid-feedback").text()).toBe("Wrong one-time code.");
  });

  it("says what the password still lacks while it is typed, and when the two differ", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked: unknown[] = [];
    server.use(
      http.post("/api/v1/setup/check", async ({ request }) => {
        asked.push(await request.json());
        return HttpResponse.json({ schema_version: 1, problems: ["This password is too short."] });
      }),
    );
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    const rules = () => wrapper.find('[aria-live="polite"].form-text');
    expect(rules().text()).toContain("At least 8 characters");
    await fill(wrapper, { username: "anna", password: "abc", repeat: "abd" });
    vi.advanceTimersByTime(400);
    await flushPromises();
    expect(asked).toEqual([{ username: "anna", password: "abc" }]);
    expect(rules().text()).toContain("This password is too short.");
    expect(rules().text()).toContain("The two new passwords differ.");
    await send(wrapper, "Create the user");
    expect(wrapper.find('input[id$="-repeat"] + .invalid-feedback, .invalid-feedback').text()).toBe(
      "The two new passwords differ.",
    );
  });

  it("sends no check of the password after the form, which would find the setup done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked: unknown[] = [];
    server.use(
      http.post("/api/v1/setup/check", async ({ request }) => {
        asked.push(await request.json());
        return HttpResponse.json({ schema_version: 1, problems: [] });
      }),
      http.post("/api/v1/setup", () => HttpResponse.json({ schema_version: 1, next: "/app/" })),
    );
    const { wrapper, opened } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    await fill(wrapper, { username: "anna", password: "correct horse", repeat: "correct horse" });
    await send(wrapper, "Create the user"); // faster than the check's delay
    vi.advanceTimersByTime(1_000);
    await flushPromises();
    expect(opened).toEqual(["/app/"]);
    expect(asked).toEqual([]);
  });

  it("shows the server's refusal of the password at its field", async () => {
    const weak = refusal(400, "This password is too common.", "password");
    server.use(
      http.post("/api/v1/setup/check", () =>
        HttpResponse.json({ schema_version: 1, problems: [] }),
      ),
      http.post("/api/v1/setup", () => HttpResponse.json(weak.body, weak.init)),
    );
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    await fill(wrapper, { username: "anna", password: "password1", repeat: "password1" });
    await send(wrapper, "Create the user");
    expect(wrapper.find(".invalid-feedback").text()).toBe("This password is too common.");
  });

  it("opens the sign-in when another browser created the first account", async () => {
    const done = refusal(409, "A user exists already; sign in as them.");
    server.use(
      http.post("/api/v1/setup/check", () =>
        HttpResponse.json({ schema_version: 1, problems: [] }),
      ),
      http.post("/api/v1/setup", () => HttpResponse.json(done.body, done.init)),
    );
    const { wrapper, opened } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    await fill(wrapper, { username: "anna", password: "correct horse", repeat: "correct horse" });
    await send(wrapper, "Create the user");
    expect(opened).toEqual(["/login"]);
  });

  it("names the commands when only the terminal creates the first account", async () => {
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "terminal",
      backups: ["2026-11-01_backup.tar.zst"],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    const commands = wrapper.findAll("pre").map((one) => one.text());
    expect(commands).toEqual([
      "docker exec -it <container> aquarium new user <name> --role admin",
      "docker exec -it <container> aquarium restore 2026-11-01_backup.tar.zst",
    ]);
    expect(wrapper.find("form").exists()).toBe(false);
  });

  it("restores a backup instead, follows it through the maintenance and then opens the sign-in", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const states = [
      () => HttpResponse.json(refusal(503, "A restore runs.").body, { status: 503 }),
      () => HttpResponse.json({ schema_version: 1, state: "running", error: null }),
      () => HttpResponse.json({ schema_version: 1, state: "done", error: null }),
    ];
    server.use(
      http.post("/api/v1/setup/restore", () =>
        HttpResponse.json({ schema_version: 1, job: 7 }, { status: 202 }),
      ),
      http.get("/api/v1/setup/restore/7", () => (states.shift() ?? states[0])?.()),
    );
    const { wrapper, opened } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: ["a.tar.zst", "b.tar.zst"],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    });
    await send(wrapper, "Restore the backup");
    expect(wrapper.find('[role="status"]').text()).toContain("job 7");
    expect(window.location.search).toBe("?job=7");
    await vi.waitFor(async () => {
      await vi.advanceTimersByTimeAsync(2000);
      expect(opened).toEqual(["/login"]);
    });
    expect(states).toEqual([]); // through the 503 of the maintenance and a restore that still ran
    history.replaceState(null, "", "/");
  });

  it("shows the fingerprint of another key and restores only once a box confirms it", async () => {
    const sent: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/setup/restore", async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ schema_version: 1, job: 7 }, { status: 202 });
      }),
      http.get("/api/v1/setup/restore/7", () =>
        HttpResponse.json({ schema_version: 1, state: "running", error: null }),
      ),
    );
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: ["a.tar.zst", "b.tar.zst"],
      other_keys: { "a.tar.zst": "3f2a 91bc" },
      without_database: [],
      minimum: 8,
      job: null,
    });
    expect(wrapper.text()).toContain("3f2a 91bc");
    const submit = wrapper.findAll("button").find((b) => b.text().includes("Restore the backup"));
    expect(submit?.attributes("disabled")).toBeDefined();
    await wrapper.find('input[type="checkbox"]').setValue(true);
    expect(submit?.attributes("disabled")).toBeUndefined();
    await send(wrapper, "Restore the backup");
    expect(sent).toEqual([{ backup: "a.tar.zst", signed_by: "3f2a 91bc" }]);
    history.replaceState(null, "", "/");
  });

  it("restores an uploaded backup after its preview, confirming another key's fingerprint first", async () => {
    const previews = [null, "7c1d e04a"];
    const asked: Record<string, unknown>[] = [];
    const sent: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/setup/preview", async ({ request }) => {
        asked.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({
          schema_version: 1,
          backup: "u.tar.zst",
          signed_by: previews.shift(),
          internal_only: false,
        });
      }),
      http.post("/api/v1/setup/restore", async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ schema_version: 1, job: 7 }, { status: 202 });
      }),
      http.get("/api/v1/setup/restore/7", () =>
        HttpResponse.json({ schema_version: 1, state: "running", error: null }),
      ),
    );
    const start = {
      mode: "first_visit",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    };
    const file = new File(["x"], "u.tar.zst");
    // Signed by this installation's key (or `soft`): restored at once, as before.
    const first = await mountIsland(SetupIsland, start);
    first.wrapper.findComponent(UploadZone).vm.$emit("done", { backup: "u.tar.zst" }, "u1", file);
    await vi.waitFor(() => expect(sent).toEqual([{ upload: "u1" }]));
    expect(asked).toEqual([{ upload: "u1" }]);
    unmountAll();
    history.replaceState(null, "", "/");
    // Another key with `strict`: its fingerprint, and the restore only once the box confirms it.
    const { wrapper } = await mountIsland(SetupIsland, start);
    wrapper.findComponent(UploadZone).vm.$emit("done", { backup: "u.tar.zst" }, "u2", file);
    await vi.waitFor(() => expect(wrapper.text()).toContain("7c1d e04a"));
    expect(sent).toHaveLength(1);
    expect(wrapper.findComponent(UploadZone).exists()).toBe(false);
    const submit = wrapper.findAll("button").find((b) => b.text().includes("Restore the backup"));
    expect(submit?.attributes("disabled")).toBeDefined();
    await wrapper.find('input[type="checkbox"]').setValue(true);
    expect(submit?.attributes("disabled")).toBeUndefined();
    await send(wrapper, "Restore the backup");
    expect(sent).toEqual([{ upload: "u1" }, { upload: "u2", signed_by: "7c1d e04a" }]);
    history.replaceState(null, "", "/");
  });

  it("says that only /config comes back of a backup with a database when none is set up here", async () => {
    const sent: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/setup/restore", async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ schema_version: 1, job: 7 }, { status: 202 });
      }),
      http.get("/api/v1/setup/restore/7", () =>
        HttpResponse.json({ schema_version: 1, state: "running", error: null }),
      ),
    );
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: ["a.tar.zst", "b.tar.zst"],
      other_keys: {},
      without_database: ["b.tar.zst"],
      minimum: 8,
      job: null,
    });
    const note = "Only the data on /config is restored";
    expect(wrapper.text()).not.toContain(note); // the first backup holds no database
    await wrapper.find("select").setValue("b.tar.zst");
    expect(wrapper.text()).toContain(note);
    expect(wrapper.find('input[type="checkbox"]').exists()).toBe(false); // nothing to tick: going on is the yes
    await send(wrapper, "Restore the backup");
    expect(sent).toEqual([{ backup: "b.tar.zst", internal_only: true }]);
    history.replaceState(null, "", "/");
  });

  it("says the same of an uploaded backup before it restores it", async () => {
    const sent: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/setup/preview", () =>
        HttpResponse.json({
          schema_version: 1,
          backup: "u.tar.zst",
          signed_by: null,
          internal_only: true,
        }),
      ),
      http.post("/api/v1/setup/restore", async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ schema_version: 1, job: 7 }, { status: 202 });
      }),
      http.get("/api/v1/setup/restore/7", () =>
        HttpResponse.json({ schema_version: 1, state: "running", error: null }),
      ),
    );
    const start = {
      mode: "first_visit",
      backups: [],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: null,
    };
    const { wrapper } = await mountIsland(SetupIsland, start);
    wrapper
      .findComponent(UploadZone)
      .vm.$emit("done", { backup: "u.tar.zst" }, "u3", new File(["x"], "u.tar.zst"));
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain("Only the data on /config is restored"),
    );
    expect(sent).toHaveLength(0); // not before the page said so
    expect(wrapper.find('input[type="checkbox"]').exists()).toBe(false);
    await send(wrapper, "Restore the backup");
    expect(sent).toEqual([{ upload: "u3", internal_only: true }]);
    history.replaceState(null, "", "/");
  });

  it("goes back to the form with the reason when the restore failed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(
      http.get("/api/v1/setup/restore/7", () =>
        HttpResponse.json({
          schema_version: 1,
          state: "failed",
          error: "The restore failed: broken.",
        }),
      ),
    );
    const { wrapper } = await mountIsland(SetupIsland, {
      mode: "first_visit",
      backups: ["a.tar.zst"],
      other_keys: {},
      without_database: [],
      minimum: 8,
      job: 7,
    });
    await vi.waitFor(async () => {
      await vi.advanceTimersByTimeAsync(2000);
      expect(wrapper.find(".alert-danger").text()).toBe("The restore failed: broken.");
    });
    expect(wrapper.find('input[id$="-username"]').exists()).toBe(true);
    history.replaceState(null, "", "/");
  });
});

describe("the signed-out island", () => {
  it("says why, counts down and then opens the sign-in", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const start = { reason: "password", login: "/login?next=%2Fapp%2Fjobs", seconds: 5 };
    const { wrapper, opened } = await mountIsland(SignedOutIsland, start);
    const status = wrapper.find('[role="status"]');
    expect(status.text()).toContain("Your password was changed elsewhere");
    expect(status.find(".visually-hidden").text()).toBe("The sign-in opens in 5 s.");
    vi.advanceTimersByTime(1000);
    await flushPromises();
    expect(status.find('[aria-hidden="true"]').text()).toBe("The sign-in opens in 4 s.");
    vi.advanceTimersByTime(4000);
    expect(opened).toEqual(["/login?next=%2Fapp%2Fjobs"]);
    expect(wrapper.find("a.btn").attributes("href")).toBe("/login?next=%2Fapp%2Fjobs");
  });

  it.each(["keydown", "pointerdown", "focusin"])("stops the countdown on %s", async (kind) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { wrapper, opened } = await mountIsland(SignedOutIsland, {
      reason: "signed-out",
      login: "/login",
      seconds: 5,
    });
    expect(wrapper.text()).toContain("You are signed out.");
    document.dispatchEvent(new Event(kind));
    vi.advanceTimersByTime(10_000);
    await flushPromises();
    expect(opened).toEqual([]);
    expect(wrapper.text()).toContain("The sign-in waits for you.");
    expect(wrapper.text()).not.toContain("opens in");
  });

  it.each([
    ["expired", "Your session has expired."],
    ["removed", "This user no longer exists."],
  ])("names the reason %s", async (reason, text) => {
    const { wrapper } = await mountIsland(SignedOutIsland, { reason, login: "/login", seconds: 5 });
    expect(wrapper.text()).toContain(text);
  });
});
