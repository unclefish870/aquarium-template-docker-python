// The tabs of the app in one browser keep step (UI-05): signing out in one signs out every other at once, and a
// changed preference (theme, language) makes the others read the session and the texts again instead of waiting for
// their next poll. A `BroadcastChannel` reaches only the tabs of the same origin, never the sending tab itself; a
// browser without it keeps the poll. The tab that signs out tells the others as its form leaves, before the server
// ended the session, so they ask for the session a few times; its `401` takes them to the sign-in as always.
import { useQueryCache } from "@pinia/colada";
import { onScopeDispose } from "vue";
import { keys } from "../api/generated";
import { readAgain } from "./polling";

export type TabMessage = { kind: "signed-out" } | { kind: "preferences" };

/** The channel the app's tabs share; the workbench listens on it too. */
export const CHANNEL = "app";
/** How often and how many milliseconds apart a tab asks for the session after another one signed out. */
export const SIGN_OUT_CHECKS = 10;
export const SIGN_OUT_PAUSE = 300;

function channel(): BroadcastChannel | null {
  return typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(CHANNEL);
}

/** Tells the other tabs; nothing without a channel. */
export function tellTabs(message: TabMessage): void {
  const sending = channel();
  sending?.postMessage(message);
  sending?.close();
}

/** Follows the other tabs while the frame lives. */
export function useTabs(): void {
  const cache = useQueryCache();
  const listening = channel();
  if (listening === null) {
    return;
  }
  let checks: ReturnType<typeof setTimeout> | undefined;
  const check = (left: number): void => {
    void readAgain(cache, keys.session());
    checks = left > 1 ? setTimeout(() => check(left - 1), SIGN_OUT_PAUSE) : undefined;
  };
  listening.onmessage = (event: MessageEvent<TabMessage>) => {
    if (event.data.kind === "signed-out") {
      clearTimeout(checks);
      check(SIGN_OUT_CHECKS);
    } else if (event.data.kind === "preferences") {
      void readAgain(cache, keys.session(), keys.texts(), keys.editPreferenceRead({}));
    }
  };
  onScopeDispose(() => {
    clearTimeout(checks);
    listening.close();
  });
}
