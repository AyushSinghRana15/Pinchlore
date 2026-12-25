"use client";
import { type FormEvent, useEffect, useState } from "react";
import { api, OFFLINE, problem } from "@/lib/api";
import { googleNote } from "@/lib/google";
import { isOpen, remember } from "@/lib/here";
import { GoogleButton } from "./GoogleButton";
import { PasswordField } from "./PasswordField";

export function SignIn() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [google, setGoogle] = useState(false);
  const [already, setAlready] = useState("");
  useEffect(() => {
    const note = googleNote();
    if (note) setError(note.text);
    api.GET("/api/sign-in").then(({ data }) => setGoogle(!!data?.google), () => {});
    if (isOpen()) api.GET("/api/family").then(({ data }) => { if (data) setAlready(data.name); else remember(false); }, () => {});
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/sign-in", { body: { who: String(form.get("who")), password: String(form.get("password")) } });
      if (!error) { remember(true); return location.assign("/app"); }
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  if (already) return (
    <div className="sheet">
      <h2>You&apos;re signed in to the {already} family</h2>
      <p>To sign in as someone else, sign out from your account page first.</p>
      <a className="primary enter" href="/app">Open your family</a>
    </div>
  );
  return (
    <form className="fields sheet" onSubmit={submit}>
      {google && <><GoogleButton onError={setError} /><p className="or">or</p></>}
      <label>Email or user ID<input name="who" required maxLength={200} autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} /></label>
      <PasswordField label="Password" />
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      <details><summary>Forgot your password?</summary><p className="soft">Ask your family organiser for a new link. Open it on this device, then choose a new password in your account within 15 minutes.</p></details>
    </form>
  );
}
