<script setup lang="ts">
// While content loads, skeleton lines stand in its place (STK-02): no spinner for page content.
import SkeletonLines from "../../components/SkeletonLines.vue";
</script>

<template>
  <SkeletonLines :widths="[9, 7, 8, 5]" />
</template>
