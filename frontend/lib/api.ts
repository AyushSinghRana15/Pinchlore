import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Family = components["schemas"]["Family"];
export type Message = components["schemas"]["Message"];
export type Person = components["schemas"]["Person"];
export type Account = components["schemas"]["Account"];
export type Overview = components["schemas"]["Overview"];
export type Managed = components["schemas"]["Managed"];

export type RecipeCard = components["schemas"]["RecipeCard"];
export type Recipe = components["schemas"]["Recipe"];
export type Guide = components["schemas"]["Guide"];

export const recording = (id: string, part: "file" | "poster" = "file") => `/api/recordings/${id}/${part}`;

export const api = createClient<paths>();

/** Turns any failed reply into a sentence a person can read. */
export function problem(error: unknown): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return "Please check what you typed. Something is missing or too long.";
  return "Something went wrong. Check your connection and try again.";
}
export const OFFLINE = "Can't reach Pinchlore. Check your connection and try again.";

export const timezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
