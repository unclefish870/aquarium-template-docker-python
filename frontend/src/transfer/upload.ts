// Uploads in pieces (module `transfer`): the one place that imports tus-js-client, loaded only when a file is
// chosen, so that no page carries it before (a test keeps it the only import). A piece goes again after an error of
// the line; after a reload the same file continues where it stopped, found by its fingerprint (purpose, name, type,
// size and time of change). The server names the largest piece it takes in its `OPTIONS` answer; a page that leaves
// stops its upload, which the same file continues later. When the last piece is there, the server's purpose takes the file, and its answer is the result,
// for example the name of an uploaded backup. Downloads need nothing here: they are links (`downloadAddress`).
// `activeUploads` counts the uploads that are sending now, in every component of the page, for whoever must know
// that one runs (the screen stays awake meanwhile, app/signals.ts).
import type { Upload as TusUpload } from "tus-js-client";
import { getCurrentScope, onScopeDispose, type Ref, ref, watch } from "vue";
import { address } from "../api/base";
import { csrfToken } from "../api/http";

/** The largest piece of an upload in megabytes when the server names none: the default of `transfer.chunk_mb`. */
export const PIECE_MB = 8;
const PIECE = PIECE_MB * 1024 * 1024;
/** The header of the server's `OPTIONS` answer with the largest piece in bytes. */
const PIECE_HEADER = "Aquarium-Piece-Size";
// How long to wait before each new try of a piece after an error of the line.
const RETRIES = [0, 1_000, 3_000, 5_000, 10_000, 20_000];

/** How many uploads of this page are sending now; a paused one is not. */
export const activeUploads = ref(0);
const sending = new Set<object>();

/** Where an upload stands. */
type UploadPhase = "idle" | "running" | "paused" | "done" | "failed";

/** What an upload needs. */
export interface UploadOptions {
  /** The purpose on the server, such as `backup`. */
  purpose: string;
  /** The name of the CSRF cookie. */
  csrfCookie: string;
  /** Where uploads are announced; the first setup has its own address. */
  endpoint?: string;
  /** Headers each request adds, such as the one-time code of the setup. */
  headers?: () => Record<string, string>;
}

/** An upload and its state, for a component. */
export interface UploadHandle {
  phase: Ref<UploadPhase>;
  /** Bytes sent and the whole size. */
  sent: Ref<number>;
  total: Ref<number>;
  /** The server's message after a failure. */
  error: Ref<string | null>;
  /** What the purpose answered once the file was complete. */
  result: Ref<Record<string, string> | null>;
  /** The upload's ID on the server, once it is complete; the setup restores by it. */
  id: Ref<string | null>;
  /** Uploads a file; resolves with the result, or `null` when it failed or was cancelled. */
  start: (file: File) => Promise<Record<string, string> | null>;
  pause: () => Promise<void>;
  resume: () => void;
  cancel: () => Promise<void>;
}

/** The address of a download: a normal link, which the browser continues itself (`Range`). */
export function downloadAddress(purpose: string, key: string): string {
  const path = key.split("/").map(encodeURIComponent).join("/");
  return address(`/api/v1/downloads/${encodeURIComponent(purpose)}/${path}`);
}

/** Hands a file to the browser's own download, as a click on its link would; nothing is held in memory. */
export function saveDownload(purpose: string, key: string): void {
  const link = document.createElement("a");
  link.href = downloadAddress(purpose, key);
  link.download = key.split("/").pop() ?? key;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
}

/** An upload to one purpose; every call of `start` begins a new one. */
export function useUpload(options: UploadOptions): UploadHandle {
  const phase = ref<UploadPhase>("idle");
  const sent = ref(0);
  const total = ref(0);
  const error = ref<string | null>(null);
  const result = ref<Record<string, string> | null>(null);
  const id = ref<string | null>(null);
  let current: TusUpload | null = null;
  let settle: (value: Record<string, string> | null) => void = () => undefined;
  const self = {};
  let gone = false;
  const count = (running: boolean): void => {
    if (running) {
      sending.add(self);
    } else {
      sending.delete(self);
    }
    activeUploads.value = sending.size;
  };
  watch(phase, (now) => count(now === "running"));
  if (getCurrentScope() !== undefined) {
    onScopeDispose(() => {
      gone = true;
      count(false);
      const upload = current;
      current = null;
      settle(null);
      void upload?.abort().catch(() => undefined); // kept on the server: the same file continues it later
    });
  }

  const headers = (): Record<string, string> => ({
    "X-CSRFToken": csrfToken(options.csrfCookie),
    ...(options.headers?.() ?? {}),
  });

  async function start(file: File): Promise<Record<string, string> | null> {
    phase.value = "running"; // before the first wait, so that no second file starts meanwhile
    const endpoint = address(options.endpoint ?? "/api/v1/uploads");
    const [{ Upload }, piece] = await Promise.all([import("tus-js-client"), pieceSize(endpoint)]);
    if (gone) {
      return null;
    }
    sent.value = 0;
    total.value = file.size;
    error.value = null;
    result.value = null;
    id.value = null;
    const done = new Promise<Record<string, string> | null>((resolve) => {
      settle = resolve;
    });
    const upload = new Upload(file, {
      endpoint,
      chunkSize: piece,
      retryDelays: RETRIES,
      metadata: { purpose: options.purpose, filename: file.name },
      headers: headers(),
      removeFingerprintOnSuccess: true,
      // The purpose belongs to it: the same file broken off for another purpose is a new upload.
      fingerprint: () =>
        Promise.resolve(
          [
            "aquarium",
            options.purpose,
            file.name,
            file.type,
            file.size,
            file.lastModified,
            endpoint,
          ].join("-"),
        ),
      onProgress: (bytes: number, size: number) => {
        sent.value = bytes;
        total.value = size;
      },
      onSuccess: () => {
        void finish(upload);
      },
      onError: (failure: Error) => {
        fail(failure);
      },
    });
    current = upload;
    const [previous] = await upload.findPreviousUploads();
    if (previous !== undefined) {
      upload.resumeFromPreviousUpload(previous);
    }
    if (current !== upload) {
      return done; // cancelled or left meanwhile
    }
    upload.start();
    return done;
  }

  async function finish(upload: TusUpload): Promise<void> {
    try {
      const response = await fetch(upload.url ?? "", {
        headers: headers(),
        credentials: "same-origin",
      });
      const body = (await response.json().catch(() => ({}))) as {
        upload?: string;
        result?: Record<string, string> | null;
        error?: { message?: string };
      };
      if (!response.ok) {
        fail(new Error(body.error?.message ?? `${response.status} ${response.statusText}`));
        return;
      }
      id.value = body.upload ?? null;
      result.value = body.result ?? {};
      sent.value = total.value;
      phase.value = "done";
      settle(result.value);
    } catch (failure) {
      fail(failure instanceof Error ? failure : new Error(String(failure)));
    }
  }

  function fail(failure: Error): void {
    error.value = serverMessage(failure) ?? failure.message;
    phase.value = "failed";
    current = null;
    settle(null);
  }

  async function pause(): Promise<void> {
    if (current !== null && phase.value === "running") {
      phase.value = "paused";
      await current.abort();
    }
  }

  function resume(): void {
    if (current !== null && phase.value === "paused") {
      phase.value = "running";
      current.start();
    }
  }

  async function cancel(): Promise<void> {
    const upload = current;
    current = null;
    phase.value = "idle";
    sent.value = 0;
    settle(null);
    if (upload !== null) {
      await upload.abort(true).catch(() => undefined); // the server forgets it, as does the browser
    }
  }

  return { phase, sent, total, error, result, id, start, pause, resume, cancel };
}

/** The largest piece the server takes, as its `OPTIONS` answer names it; the default when it names none. */
async function pieceSize(endpoint: string): Promise<number> {
  try {
    const response = await fetch(endpoint, { method: "OPTIONS", credentials: "same-origin" });
    const named = Number(response.headers.get(PIECE_HEADER));
    return Number.isSafeInteger(named) && named > 0 ? named : PIECE;
  } catch {
    return PIECE;
  }
}

/** The message of the server's error answer (`ErrorOutput`), if the failure carries one. */
function serverMessage(failure: Error): string | null {
  const response = (failure as { originalResponse?: { getBody: () => string } | null })
    .originalResponse;
  if (!response) {
    return null;
  }
  try {
    const body = JSON.parse(response.getBody()) as { error?: { message?: string } };
    return body.error?.message ?? null;
  } catch {
    return null;
  }
}
