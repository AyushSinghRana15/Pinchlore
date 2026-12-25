import { api, OFFLINE, problem } from "./api";

/** Leaves for Google's own page. Returns a sentence only when that couldn't start. */
export async function goToGoogle(link: boolean): Promise<string> {
  try {
    const { data, error } = await api.POST("/api/google", { body: { link } });
    if (!data) return problem(error);
    location.assign(data.url);
    return "";
  } catch { return OFFLINE; }
}

const PROBLEMS: Record<string, string> = {
  unknown: "That Google account isn't connected to a family yet. Sign in another way first, then add Google in your account.",
  taken: "That Google account already belongs to someone else in Pinchlore.",
  cancelled: "Google sign-in was cancelled.",
  expired: "That took too long, or was started in another window. Please try again.",
  failed: "Google couldn't confirm who you are. Please try again.",
};

/** Reads the note Google sign-in left in the address, once, and tidies the address. */
export function googleNote(): { good: boolean; text: string } | null {
  const word = new URLSearchParams(location.search).get("google");
  if (!word) return null;
  history.replaceState(null, "", location.pathname + location.hash);
  return word === "added" ? { good: true, text: "Google is connected. You can use it to sign in next time." } : { good: false, text: PROBLEMS[word] ?? PROBLEMS.failed };
}
