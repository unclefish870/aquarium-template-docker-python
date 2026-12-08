<script setup lang="ts">
// The QR code of a second factor's key (block two-factor, SEC-09), for the signed-in user's account and the sign-in
// alike: drawn from the server's numbers and path, dark on light in either scheme, so that no markup of the server
// reaches the page (SEC-08).
import { useTexts } from "../texts";

defineProps<{ side: number; path: string }>();

// Screen pixels per module.
const PIXELS = 4;
const { t } = useTexts();
</script>

<template>
  <svg
    :viewBox="`0 0 ${side} ${side}`"
    :width="side * PIXELS"
    :height="side * PIXELS"
    shape-rendering="crispEdges"
    role="img"
    :aria-label="t('web.two_factor.qr')"
  >
    <rect :width="side" :height="side" fill="#fff" />
    <path :d="path" fill="#000" />
  </svg>
</template>
