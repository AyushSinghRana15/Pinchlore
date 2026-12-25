import { api } from "./api";

/** Sends words to the family's helper. The same id on a second try can't post them twice. */
export const send = (body: string, client_id: string) => api.POST("/api/messages", { body: { body, client_id } });

/** Works on plain HTTP too, where crypto.randomUUID is missing. */
export function newId() {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
  const hex = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
