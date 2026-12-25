// Remembers that this browser has a family open, so the public pages can offer the way back in.
// It is only a hint: the real sign-in is a cookie that scripts can't read.
const KEY = "pinchlore-open";

export function remember(open: boolean) {
  try { if (open) localStorage.setItem(KEY, "1"); else localStorage.removeItem(KEY); } catch { /* private browsing */ }
}
export function isOpen() {
  try { return localStorage.getItem(KEY) === "1"; } catch { return false; }
}
