"use client";
import { useState } from "react";

/** Two kitchens at the same step. Dragging uncovers one or the other. */
export function Compare() {
  const [at, setAt] = useState(52);
  return (
    <figure className="compare">
      <div className="frame">
        <img src="/site/yours.jpg" width={960} height={540} alt="Ravi's pan. The onions are still pale." />
        <img src="/site/hers.jpg" width={960} height={540} alt="Asha's pan at the same step. The onions are dark brown." style={{ clipPath: `inset(0 ${100 - at}% 0 0)` }} />
        <span className="who left">Asha&apos;s</span><span className="who right">Ravi&apos;s</span>
        <i style={{ left: `${at}%` }} aria-hidden="true" />
        <input type="range" min={0} max={100} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-label="Compare Asha's pan with Ravi's" />
      </div>
      <figcaption>Drag to compare. The Kapoors are an example family, and their videos are drawings.</figcaption>
    </figure>
  );
}
