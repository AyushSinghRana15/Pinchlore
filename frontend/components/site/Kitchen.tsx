"use client";
import { type ReactNode, useEffect, useRef, useState } from "react";

/** Shows the drawing at once, then swaps in the 3D version when it's ready and the device can show it. */
export function Kitchen({ children }: { children: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null), spot = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const thrifty = (navigator as { connection?: { saveData?: boolean } }).connection?.saveData;
    if (thrifty) return;
    let gone = false, stop = () => {};
    import("@/lib/kitchen").then(({ cook }) => {
      const c = canvas.current;
      if (gone || !c) return;
      stop = cook(c, c.closest<HTMLElement>(".hero")!, spot.current!, matchMedia("(prefers-reduced-motion: reduce)").matches);
      setReady(true);
    }).catch(() => { /* No 3D here: the drawing stays. */ });
    return () => { gone = true; stop(); };
  }, []);
  return <><canvas ref={canvas} className={ready ? "ready" : ""} aria-hidden="true" /><div className="kitchen" ref={spot}>{children}</div></>;
}
