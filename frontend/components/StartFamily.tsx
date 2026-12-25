"use client";
import { type FormEvent, useState } from "react";
import { api, OFFLINE, problem, timezone } from "@/lib/api";
import { PersonFields, readPerson } from "./PersonFields";

export function StartFamily({ onDone }: { onDone: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/families", { body: { family_name: String(form.get("family")).trim(), you: { ...readPerson(form), timezone: timezone() } } });
      if (error) setError(problem(error)); else onDone();
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  return (
    <main className="card-page">
      <img src="/icon.svg" alt="" />
      <h1>Family recipes, from the people who make them</h1>
      <p>Start a private space for your family, then invite the people whose cooking you want to keep.</p>
      <form className="fields" onSubmit={submit}>
        <label>Family name<input name="family" required maxLength={80} placeholder="Singh" /></label>
        <PersonFields you />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? "Starting…" : "Start our family"}</button>
      </form>
      <p className="soft">Already invited? Open the link your family organiser sent you.</p>
    </main>
  );
}
