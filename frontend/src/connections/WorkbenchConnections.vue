<script setup lang="ts">
// The workbench's section (UI-12). The connections to services outside the program:
// a service not set up yet, one whose secret is missing, one without TLS that did not answer its check, one ready
// that answered, and an SFTP server whose host key is not pinned yet; below, a webhook that delivers and one with failed and waiting deliveries over plain HTTP. Demo data
// from a fixed day, so that the screenshots compare; the buttons act on nothing here.
import { REFERENCE } from "../workbench/demo";
import type { Check, Connection, Webhook } from "./connections";
import ConnectionTable from "./ConnectionTable.vue";
import WebhookTable from "./WebhookTable.vue";

const DAY_MS = 86_400_000;

function day(offset: number): string {
  return new Date(REFERENCE.getTime() + offset * DAY_MS).toISOString();
}

// Names of products, the same in every language.
const NAMES: Readonly<Record<string, string>> = {
  home_assistant: "Home Assistant",
  paperless: "Paperless-ngx",
  printer: "OctoPrint",
  scans: "Scans (NAS)",
  weather: "Open-Meteo",
};

const CONNECTIONS: readonly Connection[] = [
  {
    name: "home_assistant",
    need: "home_assistant",
    multiple: false,
    purpose: "Switches the pump and reads the water temperature.",
    auth_offered: ["bearer"],
    set_up: true,
    base_url: "https://ha.home.arpa/api/",
    auth: "bearer",
    header: null,
    secret: "stored",
    without_tls: false,
    timeout_seconds: 30,
    changed: day(-12),
    kind: "http",
    host_key: null,
  },
  {
    name: "paperless",
    need: "paperless",
    multiple: false,
    purpose: "Files the monthly report.",
    auth_offered: ["header", "basic"],
    set_up: true,
    base_url: "https://paperless.home.arpa/api/",
    auth: "header",
    header: "Authorization",
    secret: "missing",
    without_tls: false,
    timeout_seconds: 60,
    changed: day(-2),
    kind: "http",
    host_key: null,
  },
  {
    name: "printer",
    need: "printer",
    multiple: false,
    purpose: "Prints the labels of new tanks.",
    auth_offered: ["header"],
    set_up: true,
    base_url: "http://192.168.1.40/api/",
    auth: "header",
    header: "X-Api-Key",
    secret: "docker",
    without_tls: true,
    timeout_seconds: 10,
    changed: day(-40),
    kind: "http",
    host_key: null,
  },
  {
    name: "weather",
    need: "weather",
    multiple: false,
    purpose: "Reads the forecast for the pond.",
    auth_offered: ["none"],
    set_up: false,
    base_url: null,
    auth: null,
    header: null,
    secret: "none",
    without_tls: false,
    timeout_seconds: 30,
    changed: null,
    kind: "http",
    host_key: null,
  },
  {
    name: "scans",
    need: "scans",
    multiple: false,
    purpose: "Keeps the scanned logbooks on the NAS.",
    auth_offered: ["password", "key"],
    set_up: true,
    base_url: "sftp://aquarium@nas.home.arpa/scans",
    auth: "key",
    header: null,
    secret: "docker",
    without_tls: false,
    timeout_seconds: 30,
    changed: day(-5),
    kind: "sftp",
    host_key: null,
  },
];
const CHECKS: Readonly<Record<string, Check>> = {
  home_assistant: { reachable: true, ms: 42 },
  printer: { reachable: false, ms: 3004 },
};
const WEBHOOKS: readonly Webhook[] = [
  {
    name: "n8n",
    url: "https://n8n.home.arpa/webhook/aquarium",
    events: ["job_finished", "backup_failed"],
    created: day(-90),
    without_tls: false,
    waiting: 0,
    failed: 0,
    last_delivered: day(-1),
  },
  {
    name: "old-nas",
    url: "http://192.168.1.10:8080/hooks",
    events: ["backup_created"],
    created: day(-300),
    without_tls: true,
    waiting: 2,
    failed: 5,
    last_delivered: day(-30),
  },
];
</script>

<template>
  <div class="vstack gap-3">
    <div class="card">
      <ConnectionTable
        :connections="CONNECTIONS"
        :checks="CHECKS"
        :busy="false"
        :label="(name) => NAMES[name] ?? name"
      />
    </div>
    <div class="card">
      <WebhookTable :webhooks="WEBHOOKS" :busy="false" />
    </div>
  </div>
</template>
