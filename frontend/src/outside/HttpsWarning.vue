<script setup lang="ts">
// The warning of the pages of accesses when the page came without HTTPS from another machine (SEC-07, block
// `external-access`): tokens and secrets travel with every call of an access, readable on the way.
import { BAlert } from "bootstrap-vue-next";
import { useTexts } from "../texts";
import { withoutHttps } from "./https";

const { t } = useTexts();
const insecure = withoutHttps(window.location);
</script>

<template>
  <BAlert v-if="insecure" :model-value="true" variant="warning">
    {{ t("vue.status.without_https") }}
  </BAlert>
</template>
