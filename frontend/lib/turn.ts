import { flushSync } from "react-dom";

/** Changes the screen with a short animation where the browser can, and at once where it can't. */
export function turn(change: () => void) {
  if (!document.startViewTransition || document.hidden || matchMedia("(prefers-reduced-motion: reduce)").matches) return change();
  const moving = document.startViewTransition(() => flushSync(change));
  moving.ready.catch(() => { /* Interrupted by the next change, which is fine. */ });
  moving.finished.catch(() => {});
}
export const within = <T,>(work: Promise<T>, ms: number) => Promise.race([work.catch(() => undefined), new Promise<void>((done) => setTimeout(done, ms))]);
