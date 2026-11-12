// The change of page (STK-02, UI-14): the old and the new view cross-fade with the browser's View Transitions API, as
// long as the token `duration`; without the API, or with reduced motion, the view changes at once. The router waits
// until the browser took its picture of the old view, then shows the new one; the transition ends once Vue drew it.
// A change of the query alone, such as a filter of a list, stays a change within the view and never fades.
import { nextTick } from "vue";
import type { Router } from "vue-router";

/** Whether the browser can fade between two states and the person wants motion. */
export function canTransition(view: Window = window): boolean {
  const reduced =
    typeof view.matchMedia === "function" &&
    view.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return typeof view.document.startViewTransition === "function" && !reduced;
}

/** Runs `change` as a view transition where it can, else at once; resolves once the new state is drawn. */
export async function transition(
  change: () => void | Promise<void>,
  view: Window = window,
): Promise<void> {
  if (!canTransition(view)) {
    await change();
    return;
  }
  await view.document.startViewTransition(async () => {
    await change();
    await nextTick();
  }).updateCallbackDone;
}

/** Lets every change of view of the router cross-fade. */
export function useViewTransitions(router: Router, view: Window = window): void {
  let drawn: (() => void) | undefined;
  const finish = () => {
    drawn?.();
    drawn = undefined;
  };
  router.beforeResolve((to, from) => {
    if (from.matched.length === 0 || to.path === from.path || !canTransition(view)) {
      return true;
    }
    return new Promise<boolean>((ready) => {
      view.document.startViewTransition(
        () =>
          new Promise<void>((done) => {
            drawn = done;
            ready(true);
          }),
      );
    });
  });
  router.afterEach(async () => {
    await nextTick();
    finish();
  });
  router.onError(finish);
}
