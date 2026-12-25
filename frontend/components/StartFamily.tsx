"use client";
import { type FormEvent, useEffect, useState } from "react";
import { api, OFFLINE, problem, timezone } from "@/lib/api";
import { isOpen, remember } from "@/lib/here";
import { PersonFields, readPerson } from "./PersonFields";

export function StartFamily() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [already, setAlready] = useState("");
  // Starting another family would sign this browser out of the first one, so say so.
  useEffect(() => {
    if (isOpen()) api.GET("/api/family").then(({ data }) => { if (data) setAlready(data.name); else remember(false); }, () => {});
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/families", { body: { family_name: String(form.get("family")).trim(), you: { ...readPerson(form), timezone: timezone() } } });
      if (!error) { remember(true); return location.assign("/app#family"); }
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  if (already) return (
    <div className="sheet">
      <h2>You&apos;re already in the {already} family</h2>
      <p>To start another one, sign out from its Family page first.</p>
      <a className="primary enter" href="/app">Open your family</a>
    </div>
  );
  return (
    <form className="fields sheet" onSubmit={submit}>
      <label>Family name<input name="family" required maxLength={80} placeholder="Singh" /></label>
      <PersonFields you />
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Starting…" : "Start our family"}</button>
    </form>
  );
}
