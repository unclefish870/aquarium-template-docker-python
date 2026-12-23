<script setup lang="ts">
// The workbench's section (UI-12). What a user stored to sign in elsewhere (block `user-secrets`): an entry in each
// state, and the form that replaces one. Demo data from a fixed day, so that the screenshots compare; the form acts on
// the server as on its page.
import { useTexts } from "../app/session";
import { demo, REFERENCE } from "../workbench/demo";
import UserSecretForm from "./UserSecretForm.vue";
import UserSecretTable from "./UserSecretTable.vue";
import type { Label, UserSecret } from "./user-secrets";

const DAY_MS = 86_400_000;
const { language } = useTexts();
const words = demo(language.value, 102);

function day(offset: number): string {
  return new Date(REFERENCE.getTime() + offset * DAY_MS).toISOString();
}

const WEBMAIL: UserSecret = {
  name: "webmail",
  state: "stored",
  with_login: true,
  login: "ada@example.org",
  changed: day(-20),
};
const SECRETS: readonly UserSecret[] = [
  { name: "calendar", state: "missing", with_login: true, login: null, changed: null },
  { name: "photo_service", state: "unreadable", with_login: false, login: null, changed: day(-90) },
  { name: "old_archive", state: "unused", with_login: false, login: null, changed: day(-300) },
  WEBMAIL,
];
const PURPOSES = new Map(SECRETS.map((secret) => [secret.name, words.lorem.sentence(6)]));

const label = (secret: UserSecret): Label => ({
  name: secret.name,
  purpose: PURPOSES.get(secret.name) ?? "",
});
</script>

<template>
  <div class="vstack gap-3">
    <div class="card">
      <UserSecretTable :secrets="SECRETS" :busy="false" :label="label" />
    </div>
    <UserSecretForm :secret="WEBMAIL" :label="label(WEBMAIL)" />
  </div>
</template>
