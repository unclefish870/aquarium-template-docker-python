// Cues for a job's end (block feedback): the chosen ones sound and speak when one of the account's jobs ended, none
// without a choice; the outputs do nothing in a browser without them, and a notification shows only when allowed.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { JobList, SettingsView } from "../../src/api/generated";
import { allowNotifications, notifySystem, supported } from "../../src/feedback/outputs";
import { mountApp, unmountAll } from "../app/mount";
import { answers, job, server } from "../server";

type Job = JobList["jobs"][number];

afterEach(() => {
  unmountAll();
  vi.unstubAllGlobals();
  localStorage.clear();
  document.title = "";
});

/** Answers `dir job` with these jobs, as changed later by `next()`. */
function jobs(first: Job[]) {
  let now = first;
  server.use(
    http.get("/api/v1/dir/job", () =>
      HttpResponse.json({ schema_version: 1, jobs: now, next: null }),
    ),
  );
  return (next: Job[]) => {
    now = next;
  };
}

/** The account's own settings with the cues it chose. */
function chosen(on: Record<string, boolean>): void {
  const view: SettingsView = {
    schema_version: 1,
    entries: Object.entries(on).map(([key, value]) => ({
      key,
      value: String(value),
      default: "false",
      source: "user",
    })),
    changed: false,
    version: 1,
    before: [],
  };
  server.use(answers.settings(view));
}

/** Waits for the next poll of a changed list (FASTEST, polling.ts). */
const nextPoll = () => new Promise((resolve) => setTimeout(resolve, 2_200));

/** Speech that only records what it was told. */
function speech() {
  const speak = vi.fn();
  vi.stubGlobal("speechSynthesis", { speak });
  vi.stubGlobal(
    "SpeechSynthesisUtterance",
    class {
      lang = "";
      constructor(readonly text: string) {}
    },
  );
  return speak;
}

describe("the cues of a job that ended", () => {
  it("are said when the account chose so", async () => {
    const speak = speech();
    chosen({ "ui.speech": true, "ui.sounds": false, "ui.notifications": false });
    const change = jobs([job({ id: 1, state: "running", task: "scan" })]);
    await mountApp("/");
    await flushPromises();
    change([job({ id: 1, state: "finished", task: "scan" })]);
    await nextPoll();
    await flushPromises();
    expect(speak).toHaveBeenCalledTimes(1);
    expect(speak.mock.calls[0]?.[0]).toMatchObject({ text: "scan finished.", lang: "en" });
  });

  it("stay silent without a choice", async () => {
    const speak = speech();
    chosen({ "ui.speech": false, "ui.sounds": false, "ui.notifications": false });
    const change = jobs([job({ id: 1, state: "running", task: "scan" })]);
    await mountApp("/");
    await flushPromises();
    change([job({ id: 1, state: "failed", task: "scan" })]);
    await nextPoll();
    await flushPromises();
    expect(speak).not.toHaveBeenCalled();
  });
});

describe("the outputs", () => {
  it("say what a browser without them cannot do, and do nothing there", async () => {
    expect(supported()).toMatchObject({ notifications: false });
    expect(await allowNotifications()).toBe(false);
    expect(() => notifySystem("aquarium", "done", "job-1", () => undefined)).not.toThrow();
  });

  it("show a notification only when allowed, and open what it is about on a click", async () => {
    const shown: { title: string; options: NotificationOptions; onclick: (() => void) | null }[] =
      [];
    class Shown {
      static permission = "default";
      static requestPermission = vi.fn(async () => {
        Shown.permission = "granted";
        return "granted";
      });
      onclick: (() => void) | null = null;
      close = vi.fn();
      constructor(title: string, options: NotificationOptions) {
        shown.push(this as unknown as (typeof shown)[number]);
        Object.assign(this, { title, options });
      }
    }
    vi.stubGlobal("Notification", Shown);
    const opened = vi.fn();
    notifySystem("aquarium", "scan finished.", "job-1", opened);
    expect(shown).toEqual([]);
    expect(await allowNotifications()).toBe(true);
    expect(Shown.requestPermission).toHaveBeenCalledTimes(1);
    notifySystem("aquarium", "scan finished.", "job-1", opened);
    expect(shown[0]).toMatchObject({
      title: "aquarium",
      options: { body: "scan finished.", tag: "job-1" },
    });
    const forward = vi.spyOn(window, "focus").mockImplementation(() => undefined);
    shown[0]?.onclick?.();
    expect(forward).toHaveBeenCalledTimes(1);
    expect(opened).toHaveBeenCalledTimes(1);
    forward.mockRestore();
  });

  it("go through the service worker where the browser refuses the constructor, and never throw", async () => {
    const Refused = Object.assign(
      function refused(): never {
        throw new TypeError(
          "Illegal constructor. Use ServiceWorkerRegistration.showNotification()",
        );
      },
      { permission: "granted" },
    );
    vi.stubGlobal("Notification", Refused);
    const showNotification = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { getRegistration: async () => ({ showNotification }) },
    });
    try {
      expect(() => notifySystem("aquarium", "scan finished.", "job-1", vi.fn())).not.toThrow();
      await flushPromises();
      expect(showNotification).toHaveBeenCalledWith("aquarium", {
        body: "scan finished.",
        tag: "job-1",
        icon: "/icon.svg",
      });
    } finally {
      Reflect.deleteProperty(navigator, "serviceWorker");
    }
  });
});
