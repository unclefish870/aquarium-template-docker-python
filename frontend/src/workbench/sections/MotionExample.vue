<script setup lang="ts">
// motion-v for motion on the spring (STK-02): a knob that is pulled and springs back, and a panel that comes and goes
// moving, its leaving on the spring too. With reduced motion (MotionConfig in the frame) nothing moves and the panel only fades.
import { BButton } from "bootstrap-vue-next";
import { AnimatePresence, motion } from "motion-v";
import { ref } from "vue";
import { useTexts } from "../../app/session";
import { APPEAR, SPRING } from "../../components/motion";

const { t } = useTexts();
const open = ref(false);
</script>

<template>
  <div class="vstack gap-3">
    <div class="workbench-track">
      <motion.div
        class="workbench-knob"
        drag="x"
        :drag-constraints="{ left: 0, right: 0 }"
        :drag-elastic="0.5"
        :drag-transition="{ bounceStiffness: SPRING.stiffness, bounceDamping: SPRING.damping }"
        :while-drag="{ scale: 1.05 }"
      >
        {{ t("vue.workbench.sample.pull") }}
      </motion.div>
    </div>
    <div>
      <BButton
        variant="outline-secondary"
        size="sm"
        :aria-expanded="open"
        @click="open = !open"
      >
        {{ t(open ? "vue.workbench.sample.panel_hide" : "vue.workbench.sample.panel_show") }}
      </BButton>
    </div>
    <AnimatePresence>
      <motion.div
        v-if="open"
        key="panel"
        class="card card-body"
        :initial="APPEAR.initial"
        :animate="APPEAR.animate"
        :exit="APPEAR.exit"
        :transition="SPRING"
      >
        {{ t("vue.workbench.sample.panel_text") }}
      </motion.div>
    </AnimatePresence>
  </div>
</template>
