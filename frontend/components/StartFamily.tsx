"use client";
import { type FormEvent, useEffect, useState } from "react";
import { api, OFFLINE, problem, timezone } from "@/lib/api";
import { goToGoogle } from "@/lib/google";
import { isOpen, remember } from "@/lib/here";
import { LoginFields, readLogin } from "./LoginFields";
import { PersonFields, readPerson } from "./PersonFields";

export function StartFamily() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [already, setAlready] = useState("");
  const [google, setGoogle] = useState(false); // offered here at all
  const [withGoogle, setWithGoogle] = useState(false);
  // Starting another family would sign this browser out of the first one, so say so.
  useEffect(() => {
    api.GET("/api/sign-in").then(({ data }) => setGoogle(!!data?.google), () => {});
    if (isOpen()) api.GET("/api/family").then(({ data }) => { if (data) setAlready(data.name); else remember(false); }, () => {});
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/families", { body: {
        family_name: String(form.get("family")).trim(), you: { ...readPerson(form), timezone: timezone() }, login: withGoogle ? null : readLogin(form),
      } });
      if (!error) {
        remember(true);
        // The family exists from here on, so a problem with Google is shown on the account page, not in this form.
        if (withGoogle && !(await goToGoogle(true))) return;
        return location.assign(withGoogle ? "/app?google=failed#account" : "/app#manage");
      }
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  if (already) return (
    <div className="sheet">
      <h2>You&apos;re already in the {already} family</h2>
      <p>To start another one, sign out from your account page first.</p>
      <a className="primary enter" href="/app">Open your family</a>
    </div>
  );
  return (
    <form className="fields sheet" onSubmit={submit}>
      <label>Family name<input name="family" required maxLength={80} placeholder="Singh" /></label>
      <PersonFields you />
      <fieldset className="login">
        <legend>How you&apos;ll sign in</legend>
        {google && (
          <div className="choice">
            <label><input type="radio" name="way" checked={!withGoogle} onChange={() => setWithGoogle(false)} />Email and password</label>
            <label><input type="radio" name="way" checked={withGoogle} onChange={() => setWithGoogle(true)} />Google</label>
          </div>
        )}
        {withGoogle ? <p className="soft">Next, you&apos;ll choose your Google account.</p> : <LoginFields />}
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Starting…" : withGoogle ? "Start with Google" : "Start our family"}</button>
      <p className="soft">Already have a family here? <a href="/sign-in">Sign in</a></p>
    </form>
  );
}
