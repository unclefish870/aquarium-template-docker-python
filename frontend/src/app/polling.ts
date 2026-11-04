// Polling (UI-02): a query asks the server again and again instead of a connection that stays open. It starts
// fast, waits twice as long after every answer that changed nothing (with the ETag, a `304`, and the same object
// again, api/http.ts), up to the slowest, and is fast again once something changed. In a hidden tab it pauses;
// when the tab is shown again, it asks at once. After a change, `readAgain()` reads the queries it touched.
import type { useQueryCache } from "@pinia/colada";
import { useDocumentVisibility } from "@vueuse/core";
import { onScopeDispose, type Ref, watch } from "vue";

export interface Polled {
  data: Readonly<Ref<unknown>>;
  refetch: () => Promise<unknown>;
}

export interface PollingOptions {
  /** Milliseconds between two calls while something changes. */
  fastest?: number;
  /** Milliseconds between two calls at most. */
  slowest?: number;
}

export const FASTEST = 2_000;
export const SLOWEST = 30_000;

/** Polls the query while the calling component (or effect scope) lives. */
export function usePolling(
  query: Polled,
  { fastest = FASTEST, slowest = SLOWEST }: PollingOptions = {},
): void {
  const visibility = useDocumentVisibility();
  let wait = fastest;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;

  function schedule(): void {
    clearTimeout(timer);
    timer =
      !stopped && visibility.value === "visible" ? setTimeout(() => void ask(), wait) : undefined;
  }

  async function ask(): Promise<void> {
    const before = query.data.value;
    await query.refetch();
    wait = query.data.value === before ? Math.min(wait * 2, slowest) : fastest;
    schedule();
  }

  watch(visibility, (shown) => {
    clearTimeout(timer);
    if (shown === "visible") {
      wait = fastest;
      void ask();
    }
  });
  schedule();
  onScopeDispose(() => {
    stopped = true;
    clearTimeout(timer);
  });
}

type QueryCache = ReturnType<typeof useQueryCache>;
type QueryKey = NonNullable<NonNullable<Parameters<QueryCache["invalidateQueries"]>[0]>["key"]>;

/**
 * Reads the queries under `keys` again, every active one when none is named. A read that a newer one replaced comes
 * back aborted, and a failed one keeps its error in the query, which the view shows: neither is the caller's error.
 */
export async function readAgain(cache: QueryCache, ...keys: QueryKey[]): Promise<void> {
  const reads =
    keys.length === 0
      ? [cache.invalidateQueries()]
      : keys.map((key) => cache.invalidateQueries({ key }));
  await Promise.allSettled(reads);
}
