<script setup lang="ts">
// Connection and new versions (STK-02, UI-05): the notices of the frame, switched on here one by one; the program
// shows them on its own state, at most one at a time, and never reloads by itself.
import { BFormCheckbox } from "bootstrap-vue-next";
import { ref, useId } from "vue";
import FrameNotices from "../../app/FrameNotices.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const id = useId();
const lost = ref(false);
const maintenance = ref(false);
const update = ref(true);
</script>

<template>
  <div class="vstack gap-3">
    <div class="d-flex flex-wrap gap-3">
      <BFormCheckbox :id="`${id}-lost`" v-model="lost" switch>
        {{ t("vue.workbench.sample.lost") }}
      </BFormCheckbox>
      <BFormCheckbox :id="`${id}-maintenance`" v-model="maintenance" switch>
        {{ t("vue.workbench.sample.restoring") }}
      </BFormCheckbox>
      <BFormCheckbox :id="`${id}-update`" v-model="update" switch>
        {{ t("vue.workbench.sample.version") }}
      </BFormCheckbox>
    </div>
    <FrameNotices
      :lost="lost"
      :maintenance="maintenance"
      :update="update"
      @reload="update = false"
    />
  </div>
</template>
