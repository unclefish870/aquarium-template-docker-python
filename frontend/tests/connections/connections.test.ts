// The helpers of the page "Connections" (UI-20, block `external-connections`).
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
    });
    expect(editForm(connection({ set_up: false, base_url: null, auth: null }))).toEqual({
      url: "",
      auth: "bearer",
      header: "",
      timeout: 30,
    });
  });

  it("sends a header only for the way that has one", () => {
    const form = {
      url: " https://docs.lan/api/ ",
      auth: "header" as const,
      header: " X-Api-Key ",
      timeout: 60,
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
