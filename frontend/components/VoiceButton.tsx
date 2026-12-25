"use client";
import { useEffect, useRef, useState } from "react";
import type { Family } from "@/lib/api";
import { sendRecording } from "@/lib/upload";
import { Consent } from "./Consent";

const LONGEST = 5 * 60;

export function VoiceButton({ family, refresh, onError }: { family: Family; refresh: () => Promise<void>; onError: (text: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [state, setState] = useState<"idle" | "recording" | "sending">("idle");
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const keep = useRef(true);

  useEffect(() => {
    if (state !== "recording") return;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [state]);
  useEffect(() => { if (seconds >= LONGEST) recorder.current?.stop(); }, [seconds]);
  useEffect(() => () => { keep.current = false; if (recorder.current?.state === "recording") recorder.current.stop(); }, []);

  async function start() {
    onError(""); keep.current = true;
    let sound: MediaStream;
    try { sound = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { return onError("Can't use the microphone. Allow it in your browser's settings, or type instead."); }
    const pieces: Blob[] = [], r = new MediaRecorder(sound);
    recorder.current = r;
    r.ondataavailable = (e) => pieces.push(e.data);
    r.onstop = async () => {
      sound.getTracks().forEach((t) => t.stop());
      const message = new Blob(pieces, { type: r.mimeType });
      if (!keep.current || !message.size) return setState("idle");
      setState("sending");
      try { await sendRecording("voice", message, null, () => {}); await refresh(); } catch (e) { onError((e as Error).message); }
      setState("idle");
    };
    r.start(); setSeconds(0); setState("recording");
  }

  if (state === "recording") return (
    <div className="recording">
      <span role="timer">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span>
      <button type="button" className="quiet" onClick={() => { keep.current = false; recorder.current?.stop(); }}>Cancel</button>
      <button type="button" className="primary" onClick={() => recorder.current?.stop()}>Send</button>
    </div>
  );
  return (
    <>
      {asking && <Consent practice={family.practice} onCancel={() => setAsking(false)} onDone={() => { setAsking(false); void refresh(); void start(); }} />}
      <button type="button" className="round" disabled={state === "sending"} aria-label={state === "sending" ? "Sending voice message" : "Record a voice message"}
        onClick={() => (family.agreed ? void start() : setAsking(true))}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
      </button>
    </>
  );
}
