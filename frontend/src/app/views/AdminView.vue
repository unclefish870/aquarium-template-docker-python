<script setup lang="ts">
// The administration (UI-05), for administrators: a tile for each of its views, with what one finds there. Every
// view behind a tile leads back here; the API reference (block api-docs) is a tile like the others.
import {
  BookOpen, // aquarium:block api-docs
  Gauge,
  History,
  ScrollText,
  Settings,
  Users,
} from "@lucide/vue";
import type { Component } from "vue";
import type { RouteLocationRaw } from "vue-router";
import TileCard from "../../components/TileCard.vue";
import PageHeader from "../frame/PageHeader.vue";
import { useTexts } from "../session";

interface Tile {
  name: string;
  to: RouteLocationRaw;
  icon: Component;
}

const { t } = useTexts();
const tiles: Tile[] = [
  { name: "users", to: { name: "users" }, icon: Users },
  { name: "audit", to: { name: "audit" }, icon: History },
  { name: "events", to: { name: "events" }, icon: ScrollText },
  { name: "metrics", to: { name: "metrics" }, icon: Gauge },
  { name: "settings", to: { name: "settings" }, icon: Settings },
  { name: "api", to: { name: "api" }, icon: BookOpen }, // aquarium:block api-docs
];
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
