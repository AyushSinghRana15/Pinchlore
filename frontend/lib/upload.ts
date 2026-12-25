import { Upload } from "tus-js-client";
import { api, OFFLINE, problem } from "./api";

export type Kind = "lesson" | "attempt" | "voice";

/** Sends a recording in pieces. Choosing the same file again carries on where it stopped. */
export async function sendRecording(kind: Kind, file: Blob, recipe: string | null, onProgress: (share: number) => void): Promise<void> {
  const name = file instanceof File ? `${file.name}:${file.lastModified}` : "";
  const key = name && `upload:${kind}:${recipe}:${name}:${file.size}`;
  let id = key ? localStorage.getItem(key) : null;
  for (;;) {
    const resumed = id !== null;
    if (!id) {
      const { data, error } = await api.POST("/api/recordings", { body: { kind, size: file.size, recipe_id: recipe } })
        .catch(() => { throw new Error(OFFLINE); });
      if (!data) throw new Error(problem(error));
      id = data.id;
      if (key) localStorage.setItem(key, id);
    }
    const status = await push(`/api/recordings/${id}/data`, file, onProgress);
    if (status === 0 || (status !== 404 && status !== 410)) {
      if (status !== 0) throw new Error("The upload stopped. Check your connection and choose the same video to carry on.");
      if (key) localStorage.removeItem(key);
      return;
    }
    if (key) localStorage.removeItem(key);
    if (!resumed) throw new Error("The upload couldn't be finished. Please try again.");
    id = null; // the saved upload expired, so start a fresh one
  }
}

/** Resolves to 0 when everything arrived, or to the status that stopped it (-1 for no connection). */
function push(url: string, file: Blob, onProgress: (share: number) => void): Promise<number> {
  return new Promise((resolve) => {
    new Upload(file, {
      uploadUrl: url, chunkSize: 8_000_000, retryDelays: [0, 1000, 3000, 5000, 10000, 20000], storeFingerprintForResuming: false,
      onProgress: (sent, total) => onProgress(total ? sent / total : 0),
      onSuccess: () => resolve(0),
      onError: (e) => resolve(("originalResponse" in e && e.originalResponse?.getStatus()) || -1),
    }).start();
  });
}
