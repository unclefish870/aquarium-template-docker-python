// The tabs of one browser keep step (UI-05): a sign-out in one makes the others ask for the session until it answers
// 401, and a changed preference makes them read the session and the texts again at once.
import { useQueryCache } from "@pinia/colada";
import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import { keys } from "../../src/api/generated";
import { SIGN_OUT_CHECKS, SIGN_OUT_PAUSE, tellTabs, useTabs } from "../../src/app/tabs";
import { mountPart, unmountAll } from "./mount";

afterEach(() => {
  unmountAll();
  vi.useRealTimers();
});

/** A frame that follows the other tabs; returns the keys its cache was told to read again. */
async function follower(): Promise<unknown[][]> {
  const invalidated: unknown[][] = [];
  await mountPart(
    defineComponent({
      setup() {
        const cache = useQueryCache();
        vi.spyOn(cache, "invalidateQueries").mockImplementation(async (filters) => {
          invalidated.push([...(filters?.key ?? [])]);
        });
        useTabs();
        return () => h("p");
      },
    }),
  );
  return invalidated;
}

describe("the other tabs", () => {
  it("read the session, the texts and the preferences again after a change of preferences", async () => {
    const invalidated = await follower();
    tellTabs({ kind: "preferences" });
    await vi.waitFor(() => expect(invalidated).toHaveLength(3));
    expect(invalidated).toEqual([
      [...keys.session()],
      [...keys.texts()],
      [...keys.editPreferenceRead({})],
    ]);
  });

  it("ask for the session SIGN_OUT_CHECKS times after one signed out", async () => {
    const invalidated = await follower();
    vi.useFakeTimers();
    tellTabs({ kind: "signed-out" });
    await vi.waitFor(() => expect(invalidated).toHaveLength(1));
    await vi.advanceTimersByTimeAsync(SIGN_OUT_PAUSE * SIGN_OUT_CHECKS * 2);
    expect(invalidated).toHaveLength(SIGN_OUT_CHECKS);
    expect(invalidated.every((key) => key.join() === keys.session().join())).toBe(true);
  });
});
