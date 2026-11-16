// What the app reads before it shows a view (UI-05): the signed-in account and the program, and the texts of
// the interface (UI-15). Both are server state in Pinia Colada (UI-08); the views reach the texts through
// `useTexts()`, which App.vue provides once they are there.
import { defineQueryOptions } from "@pinia/colada";
import { address, inProgram, PAGES } from "../api/base";
import { keys, session, texts } from "../api/generated";

// The texts' key and `useTexts()` live with the texts, so that the components and the islands need no app.
export { TEXTS, type UseTexts, useTexts } from "../texts";

export const sessionQuery = defineQueryOptions({ key: keys.session(), query: () => session() });

export const textsQuery = defineQueryOptions({ key: keys.texts(), query: () => texts() });

/**
 * The page that says why the session ended (UI-03) and then opens the sign-in, which sends the browser back to where
 * it was (`next`).
 */
export function signedOutAddress(
  at: Pick<Location, "pathname" | "search" | "hash">,
  reason: string,
): string {
  // `next` is an address in the program, without the base path; the sign-in adds it again.
  const query = new URLSearchParams({
    reason,
    next: `${inProgram(at.pathname)}${at.search}${at.hash}`,
  });
  return `${address(PAGES.loggedOut)}?${query}`;
}
