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
  const [over, setOver] = useState(false);
  const dropped = useRef<File | null>(null); // waits here while consent is asked
  const [share, setShare] = useState<number | null>(null);
  const [error, setError] = useState("");

  async function send(video: File) {
    setError(""); setShare(0);
    try { await sendRecording(kind, video, recipe, setShare); await refresh(); }
    catch (e) { setError((e as Error).message); }
    setShare(null);
  }

  return (
    <div className={`video-button${over ? " over" : ""}`}
      onDragOver={(e) => { if (share === null) { e.preventDefault(); setOver(true); } }} onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault(); setOver(false);
        const [video] = e.dataTransfer.files;
        if (!video || share !== null) return;
        if (!video.type.startsWith("video/")) return setError("That isn't a video. Please choose a video file.");
        if (family.agreed) void send(video); else { dropped.current = video; setAsking(true); }
      }}>
      {asking && <Consent practice={family.practice} onCancel={() => { dropped.current = null; setAsking(false); }}
        onDone={() => { setAsking(false); void refresh(); const video = dropped.current; dropped.current = null; if (video) void send(video); else file.current?.click(); }} />}
      <input ref={file} type="file" accept="video/*" hidden aria-label={label}
        onChange={(e) => { const [video] = e.target.files ?? []; e.target.value = ""; if (video) void send(video); }} />
      {share === null
        ? <button className="primary" onClick={() => (family.agreed ? file.current?.click() : setAsking(true))}>{label}</button>
        : <label className="soft">Sending your video. Please keep this page open.<progress value={share} /></label>}
      {share === null && <p className="soft drop">Or drop a video file here.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
