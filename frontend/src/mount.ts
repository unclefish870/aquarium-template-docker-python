// Islands (UI-08, UI-09): Vue only where a page needs it, the rest stays the server's HTML.
import { type Component, createApp } from "vue";

/**
 * Mounts every island of the page: an element with `data-island="<name>"` and the props as JSON in
 * `data-props`. What the server rendered inside is the fallback without the build; the island replaces it.
 * Returns how many islands were mounted.
 */
export function mountIslands(
  islands: Readonly<Record<string, Component>>,
  root: ParentNode = document,
): number {
  let mounted = 0;
  for (const element of root.querySelectorAll<HTMLElement>("[data-island]")) {
    const name = element.dataset.island ?? "";
    const island = islands[name];
    if (island === undefined) {
      console.error(`no island is called ${name}`);
      continue;
    }
    const props = JSON.parse(element.dataset.props ?? "{}") as Record<string, unknown>;
    const app = createApp(island, props);
    // Each island is an app of its own; without a prefix of its own, useId() would give two
    // islands the same ids, and a label would point at the other island's field (UI-14).
    app.config.idPrefix = `island-${mounted}`;
    app.mount(element);
    mounted += 1;
  }
  return mounted;
}
