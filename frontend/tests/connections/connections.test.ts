// The helpers of the page "Connections" (UI-20).
import { describe, expect, it } from "vitest";
import {
  type Connection,
  editForm,
  editInput,
  emptyWebhook,
  newConnectionForm,
  newConnectionInput,
  stateOf,
  webhookInput,
} from "../../src/connections/connections";

function connection(changes: Partial<Connection> = {}): Connection {
  return {
    name: "home_assistant",
    need: "home_assistant",
    multiple: false,
    purpose: "switches the lights",
    auth_offered: ["bearer", "none"],
    set_up: true,
    base_url: "https://ha.lan/api/",
    auth: "bearer",
    header: null,
    secret: "stored",
    without_tls: false,
    timeout_seconds: 30,
    changed: "2026-11-15T08:00:00+00:00",
    kind: "http",
    host_key: null,
    ...changes,
  };
}

describe("the state of a connection", () => {
  it("names the first thing that is missing", () => {
    expect(stateOf(connection({ set_up: false }))).toEqual({
      key: "not_set_up",
      tone: "secondary",
    });
    expect(stateOf(connection({ secret: "missing" }))).toEqual({
      key: "secret_missing",
      tone: "warning",
    });
    expect(stateOf(connection({ secret: "unreadable" }))).toEqual({
      key: "secret_unreadable",
      tone: "danger",
    });
    expect(
      stateOf(connection({ kind: "sftp", base_url: "sftp://aquarium@nas.lan/scans" })),
    ).toEqual({
      key: "host_key_missing",
      tone: "warning",
    });
    expect(stateOf(connection({ kind: "sftp", host_key: "ssh-ed25519 AAAA" }))).toEqual({
      key: "ready",
      tone: "success",
    });
    expect(stateOf(connection({ without_tls: true }))).toEqual({
      key: "without_tls",
      tone: "warning",
    });
    expect(stateOf(connection())).toEqual({ key: "ready", tone: "success" });
  });
});

describe("the form of a connection", () => {
  it("starts with its values, or with the first way of its need", () => {
    expect(editForm(connection())).toEqual({
      url: "https://ha.lan/api/",
      auth: "bearer",
      header: "",
      timeout: 30,
      hostKey: "",
    });
    expect(editForm(connection({ set_up: false, base_url: null, auth: null }))).toEqual({
      url: "",
      auth: "bearer",
      header: "",
      timeout: 30,
      hostKey: "",
    });
    expect(editForm(connection({ kind: "sftp", host_key: "ssh-ed25519 AAAA" })).hostKey).toBe(
      "ssh-ed25519 AAAA",
    );
  });

  it("sends a header only for the way that has one", () => {
    const form = {
      url: " https://docs.lan/api/ ",
      auth: "header" as const,
      header: " X-Api-Key ",
      timeout: 60,
      hostKey: "",
    };
    expect(editInput("docs", form)).toEqual({
      name: "docs",
      url: "https://docs.lan/api/",
      auth: "header",
      header: "X-Api-Key",
      timeout: 60,
    });
    expect(editInput("docs", { ...form, auth: "bearer" })).not.toHaveProperty("header");
  });

  it("sends a host key only for an SFTP server and only when one was typed", () => {
    const form = {
      url: " sftp://aquarium@nas.lan/scans ",
      auth: "key" as const,
      header: "",
      timeout: 30,
      hostKey: " ssh-ed25519 AAAA ",
    };
    expect(editInput("scans", form, true)).toEqual({
      name: "scans",
      url: "sftp://aquarium@nas.lan/scans",
      auth: "key",
      timeout: 30,
      host_key: "ssh-ed25519 AAAA",
    });
    expect(editInput("scans", { ...form, hostKey: " " }, true)).not.toHaveProperty("host_key");
    expect(editInput("scans", form)).not.toHaveProperty("host_key");
  });

  it("builds a new named connection for a multiple need", () => {
    const form = newConnectionForm({
      name: "weather",
      purpose: "fetches the weather reports",
      auth_offered: ["none", "bearer"],
    });
    expect(form).toEqual({
      name: "",
      need: "weather",
      url: "",
      auth: "none",
      header: "",
      timeout: 30,
      hostKey: "",
    });
    expect(
      newConnectionInput({
        ...form,
        name: " station_b ",
        url: " https://feed.station-b.example/ ",
        auth: "header",
        header: " X-Station-Key ",
      }),
    ).toEqual({
      name: "station_b",
      need: "weather",
      url: "https://feed.station-b.example/",
      auth: "header",
      header: "X-Station-Key",
      timeout: 30,
    });
  });
});

describe("a new webhook", () => {
  it("sends its events in the order they are offered", () => {
    const form = {
      ...emptyWebhook(),
      name: " n8n ",
      url: " https://n8n.lan/x ",
      events: ["backup_failed", "job_finished"],
    };
    expect(webhookInput(form, ["job_finished", "backup_created", "backup_failed"])).toEqual({
      name: "n8n",
      url: "https://n8n.lan/x",
      events: "job_finished,backup_failed",
    });
  });
});
