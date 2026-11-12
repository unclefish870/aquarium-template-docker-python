// Upload and download in the browser (module `transfer`): useUpload drives tus-js-client with the program's pieces,
// headers and purpose, continues an earlier upload of the same file and reads the purpose's answer; UploadZone shows
// it all and gives the answer on; DownloadButton is a link to the purpose's address. tus-js-client is replaced here:
// its own tests cover the protocol, the integration tests of the server cover the other side.
import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import DownloadButton from "../../src/transfer/DownloadButton.vue";
import UploadZone from "../../src/transfer/UploadZone.vue";
import { activeUploads, downloadAddress, PIECE_MB, useUpload } from "../../src/transfer/upload";
import { mountPart, unmountAll } from "../app/mount";

interface Options {
  endpoint: string;
  chunkSize: number;
  metadata: Record<string, string>;
  headers: Record<string, string>;
  removeFingerprintOnSuccess: boolean;
  onProgress: (sent: number, total: number) => void;
  onSuccess: () => void;
  onError: (error: Error) => void;
}

/** The last upload tus-js-client was asked for, with what was done to it. */
class FakeUpload {
  static last: FakeUpload | null = null;
  static previous: unknown[] = [];
  url: string | null = null;
  started = 0;
  aborted: (boolean | undefined)[] = [];
  resumedFrom: unknown = null;

  constructor(
    readonly file: File,
    readonly options: Options,
  ) {
    FakeUpload.last = this;
  }

  start(): void {
    this.started += 1;
  }

  abort(terminate?: boolean): Promise<void> {
    this.aborted.push(terminate);
    return Promise.resolve();
  }

  findPreviousUploads(): Promise<unknown[]> {
    return Promise.resolve(FakeUpload.previous);
  }

  resumeFromPreviousUpload(previous: unknown): void {
    this.resumedFrom = previous;
  }
}

vi.mock("tus-js-client", () => ({ Upload: FakeUpload }));

const ID = "0123456789abcdef0123456789abcdef";
const FILE = new File(["0123456789"], "b.tar.gz", { type: "application/gzip" });

function current(): FakeUpload {
  if (FakeUpload.last === null) {
    throw new Error("no upload started");
  }
  return FakeUpload.last;
}

/** Lets the upload reach its end: the server answers GET with the purpose's result. */
async function complete(): Promise<void> {
  const upload = current();
  upload.url = `/api/v1/uploads/${ID}`;
  upload.options.onProgress(10, 10);
  upload.options.onSuccess();
  await flushPromises();
}

beforeEach(() => {
  FakeUpload.last = null;
  FakeUpload.previous = [];
  document.cookie = "aquarium_csrf=token123";
  vi.spyOn(globalThis, "fetch").mockImplementation(() =>
    Promise.resolve(
      new Response(
        JSON.stringify({ upload: ID, result: { backup: "aquarium-1.0-backup.tar.gz" } }),
        {
          headers: { "Content-Type": "application/json" },
        },
      ),
    ),
  );
});

afterEach(() => {
  unmountAll();
  vi.restoreAllMocks();
});

describe("useUpload", () => {
  it("sends the file in the server's pieces to its purpose, with the CSRF token and further headers", async () => {
    const upload = useUpload({
      purpose: "backup",
      csrfCookie: "aquarium_csrf",
      endpoint: "/api/v1/setup/uploads",
      headers: () => ({ "Aquarium-Setup-Code": "ABCD" }),
    });
    const done = upload.start(FILE);
    await flushPromises();
    const options = current().options;
    expect(options.endpoint).toBe("/api/v1/setup/uploads");
    expect(options.chunkSize).toBe(PIECE_MB * 1024 * 1024);
    expect(options.metadata).toEqual({ purpose: "backup", filename: "b.tar.gz" });
    expect(options.headers).toEqual({ "X-CSRFToken": "token123", "Aquarium-Setup-Code": "ABCD" });
    expect(options.removeFingerprintOnSuccess).toBe(true);
    expect(upload.phase.value).toBe("running");
    options.onProgress(4, 10);
    expect([upload.sent.value, upload.total.value]).toEqual([4, 10]);
    await complete();
    await expect(done).resolves.toEqual({ backup: "aquarium-1.0-backup.tar.gz" });
    expect(upload.phase.value).toBe("done");
    expect(upload.id.value).toBe(ID);
    expect(fetch).toHaveBeenCalledWith(
      `/api/v1/uploads/${ID}`,
      expect.objectContaining({ credentials: "same-origin" }),
    );
  });

  it("continues an earlier upload of the same file", async () => {
    FakeUpload.previous = [{ uploadUrl: `/api/v1/uploads/${ID}` }];
    const upload = useUpload({ purpose: "backup", csrfCookie: "aquarium_csrf" });
    void upload.start(FILE);
    await flushPromises();
    expect(current().resumedFrom).toEqual({ uploadUrl: `/api/v1/uploads/${ID}` });
    expect(current().started).toBe(1);
    expect(current().options.endpoint).toBe("/api/v1/uploads");
  });

  it("says the server's message when the purpose refuses the file", async () => {
    const upload = useUpload({ purpose: "backup", csrfCookie: "aquarium_csrf" });
    const done = upload.start(FILE);
    await flushPromises();
    const refusal = Object.assign(new Error("tus: unexpected response"), {
      originalResponse: {
        getBody: () => JSON.stringify({ error: { message: "b.tar.gz is no backup." } }),
      },
    });
    current().options.onError(refusal);
    await expect(done).resolves.toBeNull();
    expect([upload.phase.value, upload.error.value]).toEqual(["failed", "b.tar.gz is no backup."]);
    current().options.onError(new Error("network down"));
    expect(upload.error.value).toBe("network down");
  });

  it("pauses, continues and cancels; a cancelled upload is forgotten on the server", async () => {
    const upload = useUpload({ purpose: "backup", csrfCookie: "aquarium_csrf" });
    const done = upload.start(FILE);
    await flushPromises();
    await upload.pause();
    expect([upload.phase.value, current().aborted]).toEqual(["paused", [undefined]]);
    upload.resume();
    expect([upload.phase.value, current().started]).toEqual(["running", 2]);
    await upload.cancel();
    expect([upload.phase.value, current().aborted]).toEqual(["idle", [undefined, true]]);
    await expect(done).resolves.toBeNull();
  });

  it("counts the uploads of the page that send now, a paused one not", async () => {
    const before = activeUploads.value; // uploads of the tests before that still run
    const upload = useUpload({ purpose: "backup", csrfCookie: "aquarium_csrf" });
    void upload.start(FILE);
    await flushPromises();
    expect([upload.phase.value, activeUploads.value]).toEqual(["running", before + 1]);
    await upload.pause();
    await flushPromises();
    expect(activeUploads.value).toBe(before);
    upload.resume();
    await flushPromises();
    expect(activeUploads.value).toBe(before + 1);
    await upload.cancel();
    await flushPromises();
    expect(activeUploads.value).toBe(before);
  });
});

describe("the upload zone", () => {
  const props = {
    purpose: "backup",
    csrfCookie: "aquarium_csrf",
    label: "Drop a backup",
    hint: "A .tar.gz",
  };

  it("uploads the chosen file, shows its progress and gives the purpose's answer on", async () => {
    const wrapper = await mountPart(UploadZone, props);
    expect(wrapper.classes()).toContain("upload-zone");
    expect(wrapper.attributes("aria-label")).toBe("Drop a backup");
    expect(wrapper.text()).toContain("A .tar.gz");
    const chooser = wrapper.find("input[type=file]");
    Object.defineProperty(chooser.element, "files", { value: [FILE] });
    await chooser.trigger("change");
    await flushPromises();
    current().options.onProgress(5_000_000, 10_000_000);
    await flushPromises();
    expect(wrapper.find("[role=status]").text()).toBe("Uploading: 5 of 10 MB");
    expect(wrapper.find(".progress").exists()).toBe(true);
    await complete();
    expect(wrapper.emitted("done")).toEqual([[{ backup: "aquarium-1.0-backup.tar.gz" }, ID, FILE]]);
    expect(wrapper.find("input[type=file]").exists()).toBe(true); // ready for the next file
  });

  it("takes a dropped file, and none while disabled", async () => {
    const wrapper = await mountPart(UploadZone, { ...props, disabled: true });
    await wrapper.trigger("drop", { dataTransfer: { files: [FILE] } });
    await flushPromises();
    expect(FakeUpload.last).toBeNull();
    await wrapper.setProps({ disabled: false });
    await wrapper.trigger("dragover");
    expect(wrapper.classes()).toContain("border-primary");
    await wrapper.trigger("drop", { dataTransfer: { files: [FILE] } });
    await flushPromises();
    expect(wrapper.classes()).not.toContain("border-primary");
    expect(current().file).toBe(FILE);
  });

  it("pauses on a click and says why an upload failed", async () => {
    const wrapper = await mountPart(UploadZone, props);
    await wrapper.trigger("drop", { dataTransfer: { files: [FILE] } });
    await flushPromises();
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Pause")
      ?.trigger("click");
    await flushPromises();
    expect(wrapper.find("[role=status]").text()).toBe("Paused at 0 of 0 MB");
    expect(current().aborted).toEqual([undefined]);
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Continue")
      ?.trigger("click");
    current().options.onError(new Error("network down"));
    await flushPromises();
    expect(wrapper.find("[role=alert]").text()).toBe("The upload failed. network down");
  });
});

describe("the download button", () => {
  it("is a link to the purpose's address, each part of the key encoded", async () => {
    const wrapper = await mountPart(DownloadButton, {
      purpose: "files",
      fileKey: "2026/a b#1.jpg",
      label: "Download",
      size: "2.5 MB",
      small: true,
    });
    expect(wrapper.element.tagName).toBe("A");
    expect(wrapper.attributes("href")).toBe("/api/v1/downloads/files/2026/a%20b%231.jpg");
    expect(wrapper.attributes("download")).toBe("");
    expect(wrapper.classes()).toEqual([
      "download-button",
      "btn",
      "btn-outline-secondary",
      "btn-sm",
    ]);
    expect(wrapper.text()).toBe("Download(2.5 MB)");
    expect(downloadAddress("backup", "x.tar.gz")).toBe("/api/v1/downloads/backup/x.tar.gz");
  });
});
