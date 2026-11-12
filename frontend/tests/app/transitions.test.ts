// The change of page (STK-02, UI-14): a change of view cross-fades through the View Transitions API, the router waits
// for the browser's picture of the old view; no transition with reduced motion, without the API, at the first view or
// for a change of the query alone.
import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";
import { canTransition, transition, useViewTransitions } from "../../src/app/transitions";

const View = defineComponent({ template: "<p />" });

/** A window whose document can start view transitions, and the transitions it started. */
function browser(reduced = false) {
  const started: Promise<void>[] = [];
  const view = {
    matchMedia: (query: string) => ({ matches: reduced && query.includes("reduce") }),
    document: {
      startViewTransition(update: () => Promise<void> | void) {
        const done = Promise.resolve().then(update);
        started.push(done);
        return { updateCallbackDone: done, finished: done, ready: done };
      },
    },
  } as unknown as Window;
  return { view, started };
}

function router(view: Window): Router {
  const made = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: View },
      { path: "/jobs", component: View },
    ],
  });
  useViewTransitions(made, view);
  return made;
}

afterEach(() => vi.restoreAllMocks());

describe("view transitions", () => {
  it("cross-fade a change of view, not the first view nor a change of the query", async () => {
    const { view, started } = browser();
    const app = router(view);
    await app.push("/");
    expect(started).toHaveLength(0);
    await app.push("/jobs");
    expect(started).toHaveLength(1);
    await started[0];
    expect(app.currentRoute.value.path).toBe("/jobs");
    await app.push("/jobs?status=failed");
    expect(started).toHaveLength(1);
  });

  it("change at once with reduced motion or without the API", async () => {
    const reduced = browser(true);
    const app = router(reduced.view);
    await app.push("/");
    await app.push("/jobs");
    expect(reduced.started).toHaveLength(0);
    expect(canTransition(reduced.view)).toBe(false);
    expect(canTransition({ document: {} } as unknown as Window)).toBe(false);
  });

  it("runs a change of one view inside a transition, or at once", async () => {
    const { view, started } = browser();
    const order: string[] = [];
    await transition(() => void order.push("changed"), view);
    expect(started).toHaveLength(1);
    await transition(() => void order.push("at once"), browser(true).view);
    expect(order).toEqual(["changed", "at once"]);
  });
});
