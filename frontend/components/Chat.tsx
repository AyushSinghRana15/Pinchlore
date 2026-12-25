"use client";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, type Message, OFFLINE, problem } from "@/lib/api";

export function Chat({ messages, agent, practice, refresh }: { messages: Message[]; agent: string; practice: boolean; refresh: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  // Kept until the message arrives, so pressing Send again can't post it twice.
  const attempt = useRef<{ body: string; id: string } | null>(null);
  const last = messages.at(-1)?.id;
  // Braces matter: newer browsers return a Promise here, which React would treat as a cleanup function.
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [last]);

  async function send(event: FormEvent) {
    event.preventDefault();
    const body = text.trim();
    if (!body || busy) return;
    if (attempt.current?.body !== body) attempt.current = { body, id: newId() };
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/messages", { body: { body, client_id: attempt.current.id } });
      if (error) setError(problem(error));
      else { attempt.current = null; setText(""); await refresh(); }
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  return (
    <>
      <div className="scroll" aria-live="polite">
        {messages.map((m) => <div key={m.id} className={`bubble ${m.sender}`}>{m.body}</div>)}
        {practice && <p className="soft">Practice mode: {agent}&apos;s replies are scripted, not from the AI.</p>}
        <div ref={end} />
      </div>
      {error && <p className="error notice" role="alert">{error}</p>}
      <form className="composer" onSubmit={send}>
        <input aria-label={`Message ${agent}`} placeholder="Ask for a dish" maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} />
        <button className="primary" disabled={busy || !text.trim()}>Send</button>
      </form>
    </>
  );
}

/** Works on plain HTTP too, where crypto.randomUUID is missing. */
function newId() {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
  const hex = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
