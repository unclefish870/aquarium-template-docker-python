<script setup lang="ts">
// The workbench's section (UI-12). The accesses from outside (block `external-access`): the list with a token, a
// client that never expires and an expired token; the form of a new one with what stays closed from outside; and
// what the dialog shows once, each value to copy, closed only after the box. Demo data from a fixed day, so that the
// screenshots compare; the form and the list act on the server as on their pages.
import { ref } from "vue";
import type { AccessReport } from "../api/generated";
import { useTexts } from "../app/session";
import { REFERENCE } from "../workbench/demo";
import type { Access, Offer } from "./accesses";
import AccessForm from "./AccessForm.vue";
import AccessTable from "./AccessTable.vue";
import SecretValues from "./SecretValues.vue";

const DAY_MS = 86_400_000;
const { t } = useTexts();

function day(offset: number): string {
  return new Date(REFERENCE.getTime() + offset * DAY_MS).toISOString();
}

const N8N: Access = {
  name: "n8n",
  user: "ada",
  kind: "client",
  role: "read",
  created: day(-200),
  expires: null,
  last_used: null,
  expired: false,
  origin: null,
};
const ACCESSES: readonly Access[] = [
  {
    name: "backup-script",
    user: "ada",
    kind: "token",
    role: "operate",
    created: day(-20),
    expires: day(70),
    last_used: day(-1),
    expired: false,
    origin: null,
  },
  N8N,
  {
    name: "claude",
    user: "ada",
    kind: "connection",
    role: "read",
    created: day(-3),
    expires: day(87),
    last_used: day(0),
    expired: false,
    origin: "https://claude.ai/oauth/mcp-oauth-client-metadata",
  },
  {
    name: "old-phone",
    user: "ada",
    kind: "token",
    role: "read",
    created: day(-400),
    expires: day(-35),
    last_used: day(-60),
    expired: true,
    origin: null,
  },
];
const OFFER: Offer = {
  roles: [
    { name: "read", admin_level: false },
    { name: "operate", admin_level: false },
    { name: "maintenance", admin_level: true },
  ],
  days: 90,
};
const REPORT: AccessReport = {
  schema_version: 1,
  access: N8N,
  changed: true,
  token: null,
  client_id: "demo-client-n8n",
  secret: "demo-secret-shown-only-once",
};
const saved = ref(false);
</script>

<template>
  <div class="vstack gap-3">
    <div class="card">
      <AccessTable :accesses="ACCESSES" />
    </div>
    <AccessForm :offer="OFFER" />
    <section class="card">
      <div class="card-header">
        <h3 class="card-title">
          {{ t("vue.accesses.created_title", { access: REPORT.access.name }) }}
        </h3>
      </div>
      <div class="card-body">
        <SecretValues v-model:saved="saved" :report="REPORT" />
      </div>
    </section>
  </div>
</template>
