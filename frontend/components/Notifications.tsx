"use client";
import { useEffect, useState } from "react";
import { canNotify, notifying, turnOff, turnOn } from "@/lib/push";

export function Notifications({ pushKey, agent }: { pushKey: string | null; agent: string }) {
  const [on, setOn] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { void notifying().then(setOn); }, []);
  if (!pushKey || on === null) return null;

  async function flip() {
    setError("");
    try { await (on ? turnOff() : turnOn(pushKey!)); setOn(!on); }
    catch (e) { setError(e instanceof Error ? e.message : "That didn't work. Please try again."); }
  }
  return (
    <section>
      <h2>Notifications</h2>
      {canNotify()
        ? <><p className="soft">Know when {agent} writes to you. They never show what was said.</p>
            <button className="quiet" onClick={() => void flip()}>{on ? "Turn off on this device" : "Turn on for this device"}</button></>
        : <p className="soft">On an iPhone, first add this page to your Home Screen: tap Share, then Add to Home Screen. Then open it from there.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
