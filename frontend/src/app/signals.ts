// Signals outside the page (STK-02): what the account's own jobs do reaches it while it looks elsewhere. The frame
// (App.vue) runs `useSignals()` once; none of them disturbs, so they are always on: the tab's title starts with the
// number of the account's jobs that wait or run, the installed app's icon shows it as a badge, the tab's icon gets a
// red dot once one of them failed, until the list of jobs has been seen, and the screen stays awake while one of
// them restores a backup or an upload sends. Of several tabs, one signals (a Web Lock), never all: it alone hands
// each job that ended to `onJobEnded`, for whoever reacts to it. The jobs come from `dir job`, polled while the tab is
// shown (UI-02), and while it is hidden by the signalling tab alone, as long as a job of the account waits or runs.
// Native browser APIs only (STK-04); a browser without one of them simply does without.
import { useQuery } from "@pinia/colada";
import {
  createEventHook,
  type EventHookOn,
  useDocumentVisibility,
  useIntervalFn,
  useStorage,
  useTitle,
  useWakeLock,
} from "@vueuse/core";
import { computed, onScopeDispose, type Ref, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { address, PAGES } from "../api/base";
import { type DirJobInput, dirJob, keys } from "../api/generated";
import { activeUploads } from "../transfer/upload";
import type { Job, JobState } from "./jobs";
import { usePolling } from "./polling";
import { sessionQuery } from "./session";

/** The jobs looked at: the newest, enough to find every one of the account's that just ended. */
const LIST: DirJobInput = { limit: 50 };
/** Milliseconds between two looks of the signalling tab while it is hidden and a job waits or runs. */
const HIDDEN_POLL = 15_000;
/** The icons of the tab: the program's, and the same with a red dot (`/icon-alert.svg`). */
export const ICON = PAGES.icon;
export const ALERT_ICON = PAGES.alertIcon;
/** When the account last saw the list of jobs, in this browser. */
export const SEEN = "aquarium.signals.seen";
/** The name of the Web Lock the signalling tab holds. */
const LOCK = "aquarium.signals";

const endedJobs = createEventHook<Job>();
/** Hears each job of the account that ended while the app was open, in the signalling tab alone. */
export const onJobEnded: EventHookOn<Job> = endedJobs.on;

const WAITING: readonly JobState[] = ["queued", "running"];
const ENDED: readonly JobState[] = ["finished", "failed"];
const NUMBER = /^\(\d+\) /;

type BadgeNavigator = Navigator & {
  setAppBadge?: (count?: number) => Promise<void>;
  clearAppBadge?: () => Promise<void>;
};

/** What the signals have of this browser. */
export function supported(): { badge: boolean; wakeLock: boolean; locks: boolean } {
  return {
    badge: typeof (navigator as BadgeNavigator).setAppBadge === "function",
    wakeLock: "wakeLock" in navigator,
    locks: "locks" in navigator,
  };
}

/** Shows a number on the installed app's icon, or none with 0. */
export function badge(count: number): void {
  const nav = navigator as BadgeNavigator;
  const done = count > 0 ? nav.setAppBadge?.(count) : nav.clearAppBadge?.();
  void done?.catch(() => undefined);
}

/** The tab's title with the number in front: `(2) Jobs · Program`, the title alone without one. */
export function numbered(title: string, count: number): string {
  const bare = title.replace(NUMBER, "");
  return count > 0 ? `(${count}) ${bare}` : bare;
}

/** The jobs that ended between two looks: those that waited or ran, and new ones that ended after `since`. */
export function ended(
  before: ReadonlyMap<number, JobState> | null,
  jobs: readonly Job[],
  since: number,
): Job[] {
  if (before === null) {
    return [];
  }
  return jobs.filter((job) => {
    if (!ENDED.includes(job.state)) {
      return false;
    }
    const was = before.get(job.id);
    if (was === undefined) {
      return job.ended !== null && Date.parse(job.ended) > since;
    }
    return WAITING.includes(was);
  });
}

/** Holds the Web Lock while the scope lives; `true` in the tab that has it, in every tab without Web Locks. */
function useSignallingTab(): Ref<boolean> {
  const locks = typeof navigator === "undefined" ? undefined : navigator.locks;
  const holding = ref(locks === undefined);
  if (locks !== undefined) {
    let release: () => void = () => undefined;
    void locks
      .request(LOCK, () => {
        holding.value = true;
        return new Promise<void>((resolve) => {
          release = resolve;
        });
      })
      .catch(() => {
        holding.value = true;
      });
    onScopeDispose(() => release());
  }
  return holding;
}

/** Runs the signals while the frame lives. */
export function useSignals(): void {
  const route = useRoute();
  const session = useQuery(sessionQuery);
  const name = computed(() => session.data.value?.account.name);
  const list = useQuery({
    key: () => keys.dirJob(LIST),
    query: ({ signal }) => dirJob(LIST, { signal }),
    enabled: () => name.value !== undefined,
  });
  usePolling(list);
  const own = computed(() =>
    (list.data.value?.jobs ?? []).filter((job) => job.actor === name.value),
  );
  const waiting = computed(() => own.value.filter((job) => WAITING.includes(job.state)).length);
  const signalling = useSignallingTab();
  const visibility = useDocumentVisibility();

  // The number in the title: the frame sets the title, this puts the number in front whenever it changes.
  const title = useTitle(null, { observe: true });
  watch(
    [title, waiting],
    () => {
      const wanted = numbered(title.value ?? "", waiting.value);
      if (title.value !== null && title.value !== "" && title.value !== wanted) {
        title.value = wanted;
      }
    },
    { immediate: true },
  );
  watch(waiting, badge, { immediate: true });

  // The red dot until the list of jobs is seen; the first visit counts as seen until then.
  const seen = useStorage(SEEN, "");
  if (seen.value === "") {
    seen.value = new Date().toISOString();
  }
  watch(
    [() => route.name, own],
    () => {
      if (route.name === "jobs") {
        seen.value = new Date().toISOString();
      }
    },
    { immediate: true },
  );
  const failed = computed(() =>
    own.value.some(
      (job) =>
        job.state === "failed" &&
        job.ended !== null &&
        Date.parse(job.ended) > Date.parse(seen.value),
    ),
  );
  watch(
    failed,
    (alert) => {
      const icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
      if (icon !== null) {
        icon.href = address(alert ? ALERT_ICON : ICON);
      }
    },
    { immediate: true },
  );

  // Awake while a backup is restored or an upload sends.
  const awake = computed(
    () =>
      activeUploads.value > 0 ||
      own.value.some((job) => job.command === "restore" && WAITING.includes(job.state)),
  );
  const lock = useWakeLock();
  watch(
    awake,
    async (on) => {
      if (!lock.isSupported.value) {
        return;
      }
      try {
        await (on ? lock.request("screen") : lock.release());
      } catch {
        // The browser refused, a hidden page or a battery saver: the screen may sleep.
      }
    },
    { immediate: true },
  );

  // Each job that ended, from the signalling tab alone.
  const since = Date.now();
  let states: Map<number, JobState> | null = null;
  watch(own, (jobs) => {
    const done = ended(states, jobs, since);
    states = new Map(jobs.map((job) => [job.id, job.state]));
    if (signalling.value) {
      for (const job of done) {
        void endedJobs.trigger(job);
      }
    }
  });

  // Hidden, only the signalling tab looks, and only while a job waits or runs.
  useIntervalFn(() => {
    if (signalling.value && visibility.value === "hidden" && waiting.value > 0) {
      void list.refetch();
    }
  }, HIDDEN_POLL);
}
