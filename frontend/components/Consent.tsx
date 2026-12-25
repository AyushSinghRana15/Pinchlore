"use client";
import { useEffect, useRef, useState } from "react";
import { api, OFFLINE, problem } from "@/lib/api";

/** Asked once, before someone's first recording. */
export function Consent({ practice, onDone, onCancel }: { practice: boolean; onDone: () => void; onCancel: () => void }) {
  const box = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  useEffect(() => { box.current?.showModal(); }, []);

  async function agree() {
    try {
      const { error } = await api.POST("/api/me", { body: { agree_to_recordings: true } });
      if (error) setError(problem(error)); else onDone();
    } catch { setError(OFFLINE); }
  }

  return (
    <dialog ref={box} onCancel={onCancel} aria-labelledby="consent">
      <h2 id="consent">Before your first recording</h2>
      <ul>
        <li>A recipe video is shared with your family once the recipe is finished. A video of your own try stays private unless you ask about it. Voice messages stay private.</li>
        <li>{practice ? "In practice mode, nothing is sent to an AI." : "The sound and still pictures from it go to an AI, through a company called OpenRouter, to be understood. We only use AI providers that don't keep them."}</li>
        <li>Location and other hidden details are removed from videos.</li>
        <li>You can delete your recipes, or everything of yours, at any time.</li>
      </ul>
      <p>Please don&apos;t film anyone who hasn&apos;t agreed to it.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row">
        <button className="primary" onClick={() => void agree()}>I agree</button>
        <button className="quiet" onClick={onCancel}>Not now</button>
      </div>
    </dialog>
  );
}
