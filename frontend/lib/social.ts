import type { components } from "./schema";
import { api } from "./api";

export type PostCard = components["schemas"]["PostCard"];
export type Post = components["schemas"]["Post"];
export type Cook = components["schemas"]["Cook"];
export type Myself = components["schemas"]["Myself"];

/** The same screens appear inside the app and on the public website, at different addresses. */
export type Places = { all: string; dish: (id: string) => string; cook: (id: string) => string };
export const IN_APP: Places = { all: "#discover", dish: (id) => `#dish/${id}`, cook: (id) => `#cook/${id}` };
export const ON_SITE: Places = { all: "/recipes", dish: (id) => `/recipes/${id}`, cook: (id) => `/recipes?cook=${id}` };

export const picture = (id: string) => `/api/social/${id}/picture`;
export const post = (id: string) => ({ params: { path: { post_id: id } } });
export const cook = (id: string) => ({ params: { path: { cook_id: id } } });
export const saving = (id: string, on: boolean) => (on ? api.POST("/api/social/{post_id}/save", post(id)) : api.DELETE("/api/social/{post_id}/save", post(id)));
