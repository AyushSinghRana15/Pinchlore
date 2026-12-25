"use client";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { type Family, type Message, OFFLINE, problem, recording } from "@/lib/api";
import { newId, send as post } from "@/lib/send";
import { Clip } from "./Clip";
import { VideoButton } from "./VideoButton";
import { VoiceButton } from "./VoiceButton";

export function Chat({ messages, family, refresh }: { messages: Message[]; family: Family; refresh: () => Promise<void> }) {
  const agent = family.agent_name;
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  // Kept until the message arrives, so pressing Send again can't post it twice.
  const attempt = useRef<{ body: string; id: string } | null>(null);
  const last = messages.at(-1)?.id;
  // Shows that a reply is coming, but only for something sent just now, and not forever.
  const from = messages.at(-1)?.sender, first = useRef(true);
  const [thinking, setThinking] = useState(false);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    setThinking(from === "member");
    const enough = setTimeout(() => setThinking(false), 45_000);
    return () => clearTimeout(enough);
  }, [last, from]);
  // Braces matter: newer browsers return a Promise here, which React would treat as a cleanup function.
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [last, thinking]);

  async function send(event: FormEvent) {
    event.preventDefault();
    const body = text.trim();
    if (!body || busy) return;
    if (attempt.current?.body !== body) attempt.current = { body, id: newId() };
    setBusy(true); setError("");
    try {
      const { error } = await post(body, attempt.current.id);
      if (error) setError(problem(error));
      else { attempt.current = null; setText(""); await refresh(); }
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  return (
    <>
      <div className="scroll chat" aria-live="polite">
        {messages.map((m) => (
          <div key={m.id} className={`bubble ${m.sender}${m.id === last ? " newest" : ""}`}>
            {m.body}
            {m.recording && <audio controls preload="none" src={recording(m.recording)} />}
            {m.clips && (
              <div className="clips">
                {m.clips.lesson && <Clip label="How you make it" id={m.clips.lesson} at={m.clips.lesson_seconds} />}
                <Clip label="Their try" id={m.clips.attempt} at={m.clips.attempt_seconds} />
              </div>
            )}
            {m.card && m.recipe_id && <a className="quiet" href={`#recipe/${m.recipe_id}`}>Open the recipe</a>}
          </div>
        ))}
        {thinking && <div className="bubble agent dots" aria-hidden="true"><i /><i /><i /></div>}
        {family.video_wanted && (
          <VideoButton kind="lesson" recipe={family.video_wanted.recipe_id} label={`Send your ${family.video_wanted.dish} video`} family={family} refresh={refresh} />
        )}
        {family.practice && <p className="soft">Practice mode: {agent}&apos;s replies are scripted, not from the AI.</p>}
        <div ref={end} />
      </div>
      {error && <p className="error notice" role="alert">{error}</p>}
      <form className="composer" onSubmit={send}>
        <input aria-label={`Message ${agent}`} placeholder="Ask for a dish" maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} />
        {text.trim() ? <button className="primary" disabled={busy}>Send</button> : <VoiceButton family={family} refresh={refresh} onError={setError} />}
      </form>
    </>
  );
}
