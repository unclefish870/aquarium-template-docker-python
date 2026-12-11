<script setup lang="ts">
// The administration (UI-05): a tile for each of its views the account's role opens (rights.ts, UI-04), with what
// one finds there; an administrator sees them all. Every view behind a tile leads back here; the accesses from outside
// of every user and the API reference (block external-access) are tiles like the others; the project's own views
// below /admin/ follow them (project/routes.ts).
import { useQuery } from "@pinia/colada";
import {
  BookOpen, // aquarium:block external-access
  Cable, // aquarium:block external-connections
  Gauge,
  History,
  KeyRound,
  Plug, // aquarium:block external-access
  ScrollText,
  Users,
} from "@lucide/vue";
import { type Component, computed } from "vue";
import { type RouteLocationRaw, useRouter } from "vue-router";
import TileCard from "../../components/TileCard.vue";
import { PROJECT_ADMIN_TILES } from "../../project/routes";
import PageHeader from "../frame/PageHeader.vue";
import { grantsOf, opens } from "../rights";
import { sessionQuery, useTexts } from "../session";

interface Tile {
  name: string;
  to: RouteLocationRaw;
  icon: Component;
}

const { t } = useTexts();
const router = useRouter();
const session = useQuery(sessionQuery);
const all: Tile[] = [
  { name: "users", to: { name: "users" }, icon: Users },
  { name: "roles", to: { name: "roles" }, icon: KeyRound },
  { name: "audit", to: { name: "audit" }, icon: History },
  { name: "events", to: { name: "events" }, icon: ScrollText },
  { name: "metrics", to: { name: "metrics" }, icon: Gauge },
  // aquarium:begin block external-access
  { name: "accesses", to: { name: "allAccesses" }, icon: Plug },
  { name: "api", to: { name: "api" }, icon: BookOpen },
  // aquarium:end block external-access
  { name: "connections", to: { name: "connections" }, icon: Cable }, // aquarium:block external-connections
  ...PROJECT_ADMIN_TILES.map((tile) => ({ name: tile.name, to: { name: tile.route }, icon: tile.icon })),
];
const tiles = computed(() => {
  const grants = grantsOf(session.data.value?.account);
  return all.filter((tile) => opens(router.resolve(tile.to).meta, grants));
});
</script>

<template>
  <PageHeader :title="t('vue.admin.title')" />
  <ul class="row row-deck row-cards list-unstyled">
    <li v-for="tile in tiles" :key="tile.name" class="col-sm-6 col-lg-4">
      <TileCard :to="tile.to">
        <h2 class="card-title d-flex align-items-center gap-2 mb-1">
          <component :is="tile.icon" class="icon" aria-hidden="true" />
          {{ t(`vue.admin.tiles.${tile.name}.title`) }}
        </h2>
        <p class="text-secondary mb-0">
          {{ t(`vue.admin.tiles.${tile.name}.text`) }}
        </p>
      </TileCard>
    </li>
  </ul>
</template>
