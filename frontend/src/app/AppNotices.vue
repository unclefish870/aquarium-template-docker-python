<script setup lang="ts">
// The notices of the frame (UI-05): "no connection, reconnecting" while the program cannot be reached, "a backup is
// being restored" while it restores one, and "new version, reload" once it runs a new one. All are read out
// politely and appear with a short fade, none with reduced motion. The connection's texts are the bundled ones,
// which work before the texts of the API are there.
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed } from "vue";
import { translate } from "../texts";
import { offlineTexts, useConnection, useLastLanguage } from "./connection";
import { useTexts } from "./session";
import { useUpdates } from "./updates";

const connection = useConnection();
const updates = useUpdates();
const { t } = useTexts();
const last = useLastLanguage();
const offline = computed(() => offlineTexts(last.value));
</script>

<template>
  <div class="app-notices" role="status">
    <Transition name="appear">
      <BAlert
        v-if="connection.lost"
        :model-value="true"
        variant="warning"
        class="mb-2"
      >
        {{ translate(offline, "offline.lost") }}
      </BAlert>
    </Transition>
    <Transition name="appear">
      <BAlert
        v-if="connection.maintenance && !connection.lost"
        :model-value="true"
        variant="warning"
        class="mb-2"
      >
        {{ translate(offline, "offline.maintenance") }}
      </BAlert>
    </Transition>
    <Transition name="appear">
      <BAlert
        v-if="updates.available && !connection.lost && !connection.maintenance"
        :model-value="true"
        variant="info"
        class="mb-2 d-flex flex-wrap align-items-center gap-2"
      >
        <span>{{ t("vue.update.available") }}</span>
        <BButton variant="primary" size="sm" @click="updates.reload()">
          {{ t("vue.update.reload") }}
        </BButton>
      </BAlert>
    </Transition>
  </div>
</template>
