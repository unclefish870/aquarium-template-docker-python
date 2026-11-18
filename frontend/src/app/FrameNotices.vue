<script setup lang="ts">
// The notices of the frame as they look (UI-05): "no connection, reconnecting", "a backup is being restored", "the
// program is recovering" with the request ID, and "new version, reload", at most one at a time. AppNotices hands in the program's state, the workbench its own. All
// are read out politely and appear with a short fade, none with reduced motion. The connection's texts are the
// bundled ones, which work before the texts of the API are there.
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed } from "vue";
import { translate } from "../texts";
import { offlineTexts, useLastLanguage } from "./connection";
import { useTexts } from "./session";

const props = withDefaults(
  defineProps<{ lost: boolean; maintenance: boolean; recovering?: string | null; update: boolean }>(),
  { recovering: null },
);
const recovers = computed(() => props.recovering !== null && !props.lost && !props.maintenance);
const emit = defineEmits<{ reload: [] }>();

const { t } = useTexts();
const last = useLastLanguage();
const offline = computed(() => offlineTexts(last.value));
</script>

<template>
  <div class="frame-notices" role="status">
    <Transition name="appear">
      <BAlert
        v-if="props.lost"
        :model-value="true"
        variant="warning"
        class="mb-2"
      >
        {{ translate(offline, "offline.lost") }}
      </BAlert>
    </Transition>
    <Transition name="appear">
      <BAlert
        v-if="props.maintenance && !props.lost"
        :model-value="true"
        variant="warning"
        class="mb-2"
      >
        {{ translate(offline, "offline.maintenance") }}
      </BAlert>
    </Transition>
    <Transition name="appear">
      <BAlert
        v-if="recovers"
        :model-value="true"
        variant="warning"
        class="mb-2"
      >
        {{ translate(offline, "offline.recovering", { request_id: props.recovering ?? "" }) }}
      </BAlert>
    </Transition>
    <Transition name="appear">
      <BAlert
        v-if="props.update && !props.lost && !props.maintenance && !recovers"
        :model-value="true"
        variant="info"
        class="mb-2 d-flex flex-wrap align-items-center gap-2"
      >
        <span>{{ t("vue.update.available") }}</span>
        <BButton variant="primary" size="sm" @click="emit('reload')">
          {{ t("vue.update.reload") }}
        </BButton>
      </BAlert>
    </Transition>
  </div>
</template>
