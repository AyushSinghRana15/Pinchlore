"use client";
import type { PointerEvent, ReactNode } from "react";

/** Leans a card a little towards the pointer. Touch screens and reduced motion leave it flat. */
export function Tilt({ children, by = 5 }: { children: ReactNode; by?: number }) {
  function lean(e: PointerEvent<HTMLDivElement>) {
    if (e.pointerType === "touch") return;
    const box = e.currentTarget, r = box.getBoundingClientRect();
    box.style.setProperty("--rx", `${((e.clientY - r.top) / r.height - 0.5) * -by}deg`);
    box.style.setProperty("--ry", `${((e.clientX - r.left) / r.width - 0.5) * by}deg`);
  }
  return <div className="tilt" onPointerMove={lean} onPointerLeave={(e) => { e.currentTarget.style.removeProperty("--rx"); e.currentTarget.style.removeProperty("--ry"); }}><div>{children}</div></div>;
}
