"use client";
import { useEffect, useState } from "react";
import { api, OFFLINE, problem } from "@/lib/api";
import { remember } from "@/lib/here";

export default function Join() {
  const [token, setToken] = useState("");
  const [who, setWho] = useState<{ family_name: string; name: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const found = location.hash.slice(1);
    setToken(found);
    api.POST("/api/invites/preview", { body: { token: found } }).then(
      ({ data, error }) => (data ? setWho(data) : setError(found.length < 20 ? "This invite link is incomplete. Copy the whole link and try again." : problem(error))),
      () => setError(OFFLINE),
    );
  }, []);

  // Joining needs a tap, so message apps that preview links can't use up the invite.
  async function join() {
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/invites/accept", { body: { token } });
      if (!error) { remember(true); return location.replace("/app"); }
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  return (
    <main className="card-page">
      <img src="/icon.svg" alt="" />
      {who ? (
        <>
          <h1>Hello {who.name}</h1>
          <p>You&apos;re invited to the {who.family_name} family&apos;s private recipe space.</p>
          <button className="primary" onClick={() => void join()} disabled={busy}>{busy ? "Joining…" : `I'm ${who.name}, let me in`}</button>
          <p className="soft">Not {who.name}? Close this page and tell the person who sent it.</p>
        </>
      ) : !error && <p>Checking your invite…</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}
