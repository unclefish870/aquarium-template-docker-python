// A job that waits for a person (DAT-10): its question on the status page, on its own page and in the list, answered
// with the ID of the question that was read, and only by an account that may.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import JobApproval from "../../src/app/JobApproval.vue";
import { DETAILS, job, MEMBER, question, SESSION, server } from "../server";
import { mountApp, mountPart, unmountAll } from "./mount";

afterEach(unmountAll);

// Aquarium Core asks no question of its own; without a text the page shows the key.
const QUESTION = "approval.export";
const WAITING = job({
  id: 9,
  state: "queued",
  command: "export_job",
  task: null,
  approval: question(),
});

/** `dir job` as the server filters it: the waiting job in the lists that ask for it or for every state. */
function waitingJob(): void {
  server.use(
    http.get("/api/v1/dir/job", ({ request }) => {
      const status = new URL(request.url).searchParams.get("status");
      const jobs = status === null || status === "waiting" ? [WAITING] : [];
      return HttpResponse.json({ schema_version: 1, jobs, next: null });
    }),
    http.get("/api/v1/type/job", () =>
      HttpResponse.json({ ...DETAILS, job: WAITING, failures: [] }),
    ),
  );
}

/** Records the calls of one command. */
function calls(command: "approve" | "reject") {
  const sent: unknown[] = [];
  server.use(
    http.post(`/api/v1/${command}/job`, async ({ request }) => {
      sent.push(await request.json());
      return HttpResponse.json({ ...WAITING, approval: null });
    }),
  );
  return sent;
}

type Mounted = Awaited<ReturnType<typeof mountPart>>;
const button = (wrapper: Mounted, text: string) =>
  wrapper.findAll("button").find((found) => found.text() === text);

describe("the question of a waiting job", () => {
  it("is on the status page, and the answer names it", async () => {
    waitingJob();
    const approved = calls("approve");
    const { wrapper } = await mountApp("/");
    await flushPromises();
    expect(wrapper.text()).toContain("Job 9: export job");
    expect(wrapper.text()).toContain(QUESTION);
    const field = wrapper.find<HTMLInputElement>("input[type=text][required]");
    expect(field.attributes("aria-describedby")).toBe(
      wrapper
        .findAll("p")
        .find((found) => found.text() === QUESTION)
        ?.attributes("id"),
    );
    await field.setValue("a.txt");
    await field.element.form?.requestSubmit();
    await flushPromises();
    expect(approved).toEqual([{ job: 9, request: question().id, input: "a.txt" }]);
  });

  it("is on the page of the job, whose state says that it waits", async () => {
    waitingJob();
    const { wrapper } = await mountApp("/jobs/9");
    await flushPromises();
    expect(wrapper.find(".badge.bg-warning-lt").text()).toBe("waiting for approval");
    expect(wrapper.text()).toContain(QUESTION);
  });

  it("is found by the state in the list of jobs", async () => {
    waitingJob();
    const { wrapper } = await mountApp("/jobs?state=waiting");
    await flushPromises();
    expect(wrapper.find("table .badge.bg-warning-lt").text()).toBe("waiting for approval");
  });

  it("takes an approval without an input when it asks for none", async () => {
    const approved = calls("approve");
    const asked = { ...WAITING, approval: question({ needs_input: false }) };
    const wrapper = await mountPart(JobApproval, { job: asked, account: SESSION.account });
    expect(wrapper.find("input").exists()).toBe(false);
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(approved).toEqual([{ job: 9, request: question().id }]);
  });

  it("waits for the input it needs, and forgets it once the job asks again", async () => {
    const wrapper = await mountPart(JobApproval, { job: WAITING, account: SESSION.account });
    const approve = () => button(wrapper, "Approve")?.attributes("disabled");
    expect(approve()).toBeDefined();
    await wrapper.find("input").setValue("b.txt");
    expect(approve()).toBeUndefined();
    // The same question, read again by the poll: what was typed stays.
    await wrapper.setProps({ job: { ...WAITING, approval: question() } });
    expect(wrapper.find("input").element.value).toBe("b.txt");
    await wrapper.setProps({ job: { ...WAITING, approval: question({ id: "another" }) } });
    expect(wrapper.find("input").element.value).toBe("");
  });

  it("is rejected with one press", async () => {
    const rejected = calls("reject");
    const wrapper = await mountPart(JobApproval, { job: WAITING, account: SESSION.account });
    await button(wrapper, "Reject")?.trigger("click");
    await flushPromises();
    expect(rejected).toEqual([{ job: 9 }]);
  });

  it("is only read by who may not answer it", async () => {
    for (const account of [MEMBER.account, undefined]) {
      const wrapper = await mountPart(JobApproval, { job: WAITING, account });
      expect(wrapper.text()).toContain(QUESTION);
      expect(wrapper.findAll("button")).toEqual([]);
      expect(wrapper.find("input").exists()).toBe(false);
    }
    const none = await mountPart(JobApproval, { job: job(), account: SESSION.account });
    expect(none.text()).toBe("");
  });
});
