"use client";
import { useRef, useState } from "react";
import type { Family } from "@/lib/api";
import { type Kind, sendRecording } from "@/lib/upload";
import { Consent } from "./Consent";

/** Asks for consent if needed, then lets someone film or choose a video and sends it. */
export function VideoButton({ kind, recipe, label, family, refresh }: {
  kind: Extract<Kind, "lesson" | "attempt">; recipe: string; label: string; family: Family; refresh: () => Promise<void>;
}) {
  const file = useRef<HTMLInputElement>(null);
  const [asking, setAsking] = useState(false);
  const [share, setShare] = useState<number | null>(null);
  const [error, setError] = useState("");

  async function send(video: File) {
    setError(""); setShare(0);
    try { await sendRecording(kind, video, recipe, setShare); await refresh(); }
    catch (e) { setError((e as Error).message); }
    setShare(null);
  }

  return (
    <div className="video-button">
      {asking && <Consent practice={family.practice} onCancel={() => setAsking(false)}
        onDone={() => { setAsking(false); void refresh(); file.current?.click(); }} />}
      <input ref={file} type="file" accept="video/*" hidden aria-label={label}
        onChange={(e) => { const [video] = e.target.files ?? []; e.target.value = ""; if (video) void send(video); }} />
      {share === null
        ? <button className="primary" onClick={() => (family.agreed ? file.current?.click() : setAsking(true))}>{label}</button>
        : <label className="soft">Sending your video. Please keep this page open.<progress value={share} /></label>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
