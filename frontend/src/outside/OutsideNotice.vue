<script setup lang="ts">
// What stays closed from outside whatever an access's role (UI-18, block `external-access`): managing users, roles
// and accesses, passwords, two-factor sign-in, uploads and every command that asks for the password. Plain beside the
// form of a new access; plainly a warning once the role holds commands of the level `admin`, which an access may then
// run from outside. The roles page shows the warning too when a custom role gets such a command.
import { BAlert } from "bootstrap-vue-next";
import { useTexts } from "../texts";

defineProps<{ strong: boolean }>();

const { t } = useTexts();
</script>

<template>
  <BAlert :model-value="true" :variant="strong ? 'warning' : 'info'">
    {{ strong ? t("vue.accesses.admin_level") : t("vue.accesses.closed") }}
  </BAlert>
</template>
