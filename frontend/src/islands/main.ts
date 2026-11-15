// The Vue islands outside the app (UI-03): sign-in, setup, signed out, and with the block `external-access` the
// consent page of an MCP client. Django renders each page as a frame with
// the mount point `#island`, whose `data-island` names the island, and the island's start values (start.ts). No code
// of the app comes along: an island shows its forms with the app's components and sends them to the sign-in calls of
// the API, where Django decides; it starts in the theme the app showed last. Without the start values the page keeps
// its hint for browsers without JavaScript.
import { createBootstrap } from "bootstrap-vue-next";
import { type Component, createApp, ref } from "vue";
import { showLastTheme } from "../last-theme";
import ConsentIsland from "../outside/ConsentIsland.vue"; // aquarium:block external-access
import { TEXTS } from "../texts";
import SetupIsland from "./SetupIsland.vue";
import SignedOutIsland from "./SignedOutIsland.vue";
import SignInIsland from "./SignInIsland.vue";
import { readStart } from "./start";

/** The islands by the name of their mount point; any other name mounts nothing. */
export const ISLANDS: Readonly<Record<string, Component>> = {
  "sign-in": SignInIsland,
  setup: SetupIsland,
  "signed-out": SignedOutIsland,
  consent: ConsentIsland, // aquarium:block external-access
};

showLastTheme();
const mount = document.getElementById("island");
const island = ISLANDS[mount?.dataset.island ?? ""];
const start = readStart(document);
if (mount !== null && island !== undefined && start !== null) {
  createApp(island, { start })
    .use(createBootstrap({ orchestrator: false }))
    .provide(TEXTS, ref({ language: start.language, texts: start.texts }))
    .mount(mount);
}
