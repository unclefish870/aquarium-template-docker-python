// The account's choice of cues on its own page (block feedback): three switches, each the account's own setting
// stored at the version read; notifications only once the browser allows them, otherwise nothing is stored and the
// page says how to allow them; what the browser cannot do stays switched off.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SettingsView } from "../../src/api/generated";
import { mountApp, shown, unmountAll } from "../app/mount";
import { server } from "../server";

const TITLE = "Tones, speech and notifications";

afterEach(() => {
  unmountAll();
  vi.unstubAllGlobals();
});

const VIEW: SettingsView = {
  schema_version: 1,
  entries: [
    { key: "ui.language", value: "en", default: "en", source: "default" },
    { key: "ui.theme", value: "system", default: "system", source: "default" },
    { key: "ui.sounds", value: "false", default: "false", source: "default" },
    { key: "ui.speech", value: "false", default: "false", source: "default" },
    { key: "ui.notifications", value: "false", default: "false", source: "default" },
  ],
  changed: false,
  version: 5,
  before: [],
};

function account() {
  const sent: { body: Record<string, unknown>; version: string | null }[] = [];
  server.use(
    http.get("/api/v1/set", () => HttpResponse.json(VIEW)),
    http.post("/api/v1/set", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      sent.push({ body, version: request.headers.get("If-Match") });
      return HttpResponse.json({ ...VIEW, changed: true, version: 6 });
    }),
  );
  return sent;
}

async function page() {
  const app = await mountApp("/account");
  await flushPromises();
  await flushPromises();
  const card = app.wrapper
    .findAll(".card")
    .find((one) => one.find("h2").exists() && one.find("h2").text() === TITLE);
  if (card === undefined) {
    throw new Error(`no card ${TITLE}`);
  }
  return card;
}

const switchOf = (card: Awaited<ReturnType<typeof page>>, label: string) =>
  card
    .findAll(".form-check")
    .find((one) => one.text() === label)
    ?.get("input");

describe("the cues of the account", () => {
  it("are three switches, off by default", async () => {
    vi.stubGlobal("AudioContext", vi.fn());
    account();
    const card = await page();
    const labels = card.findAll(".form-check").map((one) => one.text());
    expect(labels).toEqual(["Sounds", "Speech", "Notifications"]);
    expect(switchOf(card, "Sounds")?.element.checked).toBe(false);
    expect(switchOf(card, "Sounds")?.element.disabled).toBe(false);
  });

  it("show what the browser cannot do switched off, with the reason", async () => {
    account();
    const card = await page();
    expect(switchOf(card, "Speech")?.element.disabled).toBe(true);
    expect(card.text()).toContain("This browser cannot do this.");
  });

  it("store a switch as the account's own setting at the version read", async () => {
    vi.stubGlobal("AudioContext", vi.fn());
    const sent = account();
    const card = await page();
    await switchOf(card, "Sounds")?.setValue(true);
    await flushPromises();
    expect(sent).toEqual([
      { body: { key: "ui.sounds", value: "true", user: "ada" }, version: '"5"' },
    ]);
  });

  it("store notifications only once the browser allows them", async () => {
    vi.stubGlobal("Notification", { permission: "denied", requestPermission: vi.fn() });
    const sent = account();
    const card = await page();
    await switchOf(card, "Notifications")?.setValue(true);
    await flushPromises();
    expect(sent).toEqual([]);
    await shown(
      ".toast",
      "The browser does not allow notifications for this page. Allow them in its settings for this site, then turn them on again.",
    );
  });
});
