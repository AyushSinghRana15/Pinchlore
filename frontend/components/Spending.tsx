"use client";
import { useState } from "react";
import type { Overview } from "@/lib/api";

const usd = (n: number) => (n > 0 && n < 0.01 ? "under $0.01" : `$${n.toFixed(2)}`);
const day = (iso: string) => new Date(`${iso}T12:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** What the AI has cost over two weeks, one bar a day. Point at a bar, or use the arrow keys, for its amount. */
export function Spending({ days, spent, limit, practice }: { days: Overview["days"]; spent: number; limit: number; practice: boolean }) {
  const [at, setAt] = useState<number | null>(null);
  const most = Math.max(...days.map((d) => d.usd)), total = days.reduce((sum, d) => sum + d.usd, 0);
  const move = (by: number) => setAt((now) => Math.min(days.length - 1, Math.max(0, (now ?? days.length) + by)));
  return (
    <section className="spending">
      <h2>What the AI costs</h2>
      <p><strong>{usd(spent)}</strong> of the {usd(limit)} allowed in the last 24 hours</p>
      {practice && <p className="soft">Practice mode is free. Nothing is sent to the AI.</p>}
      {total > 0 && <>
        <p className="soft" aria-live="polite">{at === null ? `${usd(total)} over 14 days` : `${day(days[at].day)}: ${usd(days[at].usd)}`}</p>
        <div className="bars" tabIndex={0} role="group" aria-label="Cost for each of the last 14 days. Use the left and right arrow keys." onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)}
          onKeyDown={(e) => { if (e.key === "ArrowLeft") move(-1); else if (e.key === "ArrowRight") move(1); else return; e.preventDefault(); }}>
          {days.map((d, i) => <span key={d.day} className={at === i ? "on" : undefined} onPointerEnter={() => setAt(i)}><i style={{ height: d.usd ? `max(3px, ${(d.usd / most) * 100}%)` : 0 }} /></span>)}
        </div>
        <p className="ends soft"><span>{day(days[0].day)}</span><span>{day(days.at(-1)!.day)}</span></p>
        <details><summary>Show as a table</summary><table><thead><tr><th>Day</th><th>Cost</th></tr></thead><tbody>{days.map((d) => <tr key={d.day}><td>{day(d.day)}</td><td>{usd(d.usd)}</td></tr>)}</tbody></table></details>
      </>}
    </section>
  );
}
