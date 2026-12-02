<script setup lang="ts">
// The islands (UI-03): sign-in, setup and signed out, each on Tabler's centered page of its own; here inside the app,
// with the app's texts, to compare them and to measure the contrast of their messages. The wait after too many
// tries counts down in an alert.
import { address, PAGES } from "../../api/base";
import { useTexts } from "../../app/session";
import SetupIsland from "../../islands/SetupIsland.vue";
import SignedOutIsland from "../../islands/SignedOutIsland.vue";
import SignInIsland from "../../islands/SignInIsland.vue";
import WaitAlert from "../../islands/WaitAlert.vue";

const { language } = useTexts();
const start = { language: language.value, texts: {}, csrf_cookie: "workbench", program: "aquarium" };
const login = address(PAGES.login);
</script>

<template>
  <div class="row g-3">
    <div class="col-xl-6">
      <SignInIsland :start="{ ...start, next: PAGES.app }" />
    </div>
    <div class="col-xl-6">
      <SetupIsland
        :start="{ ...start, mode: 'first_visit', backups: [], other_keys: {}, without_database: [], minimum: 8, job: null }"
      />
    </div>
    <div class="col-xl-6">
      <SignedOutIsland :start="{ ...start, reason: 'expired', login, seconds: 3600 }" />
    </div>
    <div class="col-xl-6">
      <WaitAlert :seconds="3600" />
    </div>
  </div>
</template>
