<script setup lang="ts">
// The notices of the frame (UI-05) for the program's state: the connection, a restore, the program recovering, and a
// new version, which FrameNotices shows.
import { useConnection } from "./connection";
import FrameNotices from "./FrameNotices.vue";
import { useUpdates } from "./updates";

const connection = useConnection();
const updates = useUpdates();
</script>

<template>
  <FrameNotices
    :lost="connection.lost"
    :maintenance="connection.maintenance"
    :recovering="connection.recovering"
    :update="updates.available"
    @reload="updates.reload()"
  />
</template>
