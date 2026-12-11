// CSV export of a list (module `transfer`): the button starts `export <object>` with the page's filters, waits for its
// job and hands the file to the browser's download; a failed job is said, and nothing is downloaded.
import { readdirSync, readFileSync } from "node:fs";
import { basename, resolve } from "node:path";
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";
import type { ExportReport, JobQueued } from "../../src/api/generated";
import { useFeedback } from "../../src/app/feedback";
import { createAppRouter } from "../../src/app/router";
import ExportButton from "../../src/transfer/ExportButton.vue";
import { mountPart, unmountAll } from "../app/mount";
import { server } from "../server";

const REPORT: ExportReport = {
  schema_version: 1,
  list: "job",
  rows: 12,
  file: "myprog-job-2026-11-10T17-30-05Z.csv",
  size: 300,
};

function status(state: string, result: unknown = null, error: unknown = null) {
  return {
    schema_version: 1,
    job: { id: 7, command: "export_job", state },
    result,
    error,
  };
}

/** The states the job passes through, one per poll; the last one stays. */
function jobPasses(...answers: ReturnType<typeof status>[]): void {
  let asked = 0;
  server.use(
    http.get("/api/v1/jobs/7", () =>
      HttpResponse.json(answers[Math.min(asked++, answers.length - 1)]),
    ),
  );
}

const clicked: string[] = [];

beforeEach(() => {
  clicked.length = 0;
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    clicked.push(`${this.getAttribute("href")} ${this.download}`);
  });
});

afterEach(() => {
  unmountAll();
  vi.restoreAllMocks();
});

async function settled(): Promise<void> {
  await vi.waitFor(() =>
    expect(document.querySelector(".export-button")?.hasAttribute("disabled")).toBe(false),
  );
  await flushPromises();
}

describe("ExportButton", () => {
  it("queues the export with the filters, waits for its job and downloads the file once", async () => {
    const calls: unknown[] = [];
    const exportJob = (input: object): Promise<JobQueued> => {
      calls.push(input);
      return Promise.resolve({ schema_version: 1, job: 7 });
    };
    jobPasses(status("running"), status("finished", REPORT));
    const wrapper = await mountPart(ExportButton, {
      export: exportJob,
      input: { status: "failed" },
    });
    expect(wrapper.classes()).toContain("export-button");
    expect(wrapper.text()).toBe("Export CSV");
    await wrapper.trigger("click");
    expect(wrapper.text()).toBe("Exporting …");
    await settled();
    expect(calls).toEqual([{ status: "failed" }]);
    expect(clicked).toEqual([`/api/v1/downloads/export/${REPORT.file} ${REPORT.file}`]);
    expect(document.querySelector("a[download]")).toBeNull(); // the link went again
    expect(useFeedback().notes.at(-1)).toMatchObject({
      text: "12 rows exported as CSV.",
      kind: "success",
    });
  });

  it("leaves no listener of its waits behind once the job ended", async () => {
    jobPasses(status("running"), status("finished", REPORT));
    const wrapper = await mountPart(ExportButton, {
      export: () => Promise.resolve({ schema_version: 1, job: 7 }),
    });
    await wrapper.trigger("click");
    await settled();
    expect(clicked).toHaveLength(1);
    const cleared = vi.spyOn(globalThis, "clearTimeout");
    wrapper.unmount(); // aborts: a wait that is over has nothing left to stop
    expect(cleared).not.toHaveBeenCalled();
  });

  it("says why a job failed and downloads nothing", async () => {
    const failure = { message: "The disk is full.", exit_code: 4, error_id: "E-1", argument: null };
    jobPasses(status("failed", null, failure));
    const wrapper = await mountPart(ExportButton, {
      export: () => Promise.resolve({ schema_version: 1, job: 7 }),
    });
    await wrapper.trigger("click");
    await settled();
    expect(clicked).toEqual([]);
    expect(useFeedback().notes.at(-1)).toMatchObject({ text: "The disk is full.", kind: "danger" });
  });

  it("downloads a report answered at once, without a job", async () => {
    const wrapper = await mountPart(ExportButton, {
      export: () => Promise.resolve(REPORT),
      small: true,
    });
    expect(wrapper.classes()).toContain("btn-sm");
    await wrapper.trigger("click");
    await settled();
    expect(clicked).toHaveLength(1);
  });

  it("shows a refused call as an error", async () => {
    const refused = () => Promise.reject(new Error("offline"));
    const wrapper = await mountPart(ExportButton, { export: refused });
    await wrapper.trigger("click");
    await settled();
    expect(clicked).toEqual([]);
    expect(useFeedback().notes.at(-1)?.kind).toBe("danger");
  });
});

// The views' sources, wherever they lie (a block's in its own folder), read from the folders at each run:
// `import.meta.glob` would come from Vitest's cache of transformed modules, which knows only the views of its first run.
const SOURCES = resolve(import.meta.dirname, "../../src");
const viewSource = (name: string | undefined) => {
  const file = readdirSync(SOURCES, { recursive: true, encoding: "utf-8" }).find(
    (path) => basename(path) === `${name}.vue`,
  );
  return file === undefined ? "" : readFileSync(resolve(SOURCES, file), "utf-8");
};

// A view that loads on use (`component: () => import(…)`) is loaded here for its name.
type Named = { __name?: string };
const view = async (component: unknown): Promise<Named | undefined> =>
  typeof component === "function"
    ? ((await (component as () => Promise<{ default: Named }>)()).default as Named)
    : (component as Named | undefined);

describe("every view with a list", () => {
  it("offers its export and has the button for it (DAT-06)", async () => {
    const routes = createAppRouter(createMemoryHistory()).getRoutes();
    const lists = routes.filter((route) =>
      (route.meta.commands ?? []).some((name) => name.startsWith("dir")),
    );
    expect(lists.length).toBeGreaterThanOrEqual(6);
    for (const route of lists) {
      const offered = route.meta.commands ?? [];
      for (const name of offered.filter((command) => command.startsWith("dir"))) {
        const exported = `export${name.slice(3)}`;
        expect(offered, String(route.name)).toContain(exported);
        const source = viewSource((await view(route.components?.default))?.__name);
        expect(source, String(route.name)).toMatch(
          new RegExp(`<ExportButton[^>]*:export="${exported}"`),
        );
      }
    }
  });
});
