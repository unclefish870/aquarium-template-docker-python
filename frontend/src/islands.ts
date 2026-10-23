// The islands of the pages, by the name in `data-island`; one script for all of them.
import EventsIsland from "./components/EventsIsland.vue";
import { mountIslands } from "./mount";

mountIslands({ events: EventsIsland });
