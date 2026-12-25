"use client";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { api, type Account as Ways, type Family, OFFLINE, problem } from "@/lib/api";
import { googleNote } from "@/lib/google";
import { turnOff } from "@/lib/push";
import { GoogleButton } from "./GoogleButton";
import { LoginFields, readLogin } from "./LoginFields";
import { Notifications } from "./Notifications";
import { PasswordField } from "./PasswordField";
import { PersonFields, readPerson } from "./PersonFields";

export function Account({ family, refresh, onSignOut }: { family: Family; refresh: () => Promise<void>; onSignOut: () => void }) {
  const me = family.members.find((m) => m.id === family.me)!;
  const [ways, setWays] = useState<Ways | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const [changing, setChanging] = useState(false);

  const load = useCallback(() => api.GET("/api/account").then(({ data }) => { if (data) setWays(data); }, () => setError(OFFLINE)), []);
  useEffect(() => {
    void load();
    const note = googleNote();
    if (note) (note.good ? setDone : setError)(note.text);
  }, [load]);

  async function run(work: () => Promise<{ error?: unknown }>, said = "") {
    setBusy(true); setError(""); setDone("");
    try {
      const { error } = await work();
      if (error) setError(problem(error)); else { setDone(said); await load(); }
      setBusy(false);
      return !error;
    } catch { setError(OFFLINE); }
    setBusy(false);
    return false;
  }
  function details(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const person = readPerson(new FormData(event.currentTarget));
    void run(async () => { const r = await api.POST("/api/me", { body: { person } }); await refresh(); return r; }, "Your details are saved.");
  }
  async function password(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (await run(() => api.POST("/api/account/password", { body: { ...readLogin(form), current: String(form.get("current") ?? "") } }), "Saved. You can use it to sign in on any device.")) setChanging(false);
  }
  const remove = (kind: "password" | "google", what: string) => {
    if (confirm(`Stop using ${what} to sign in?`)) void run(() => api.DELETE("/api/account/{kind}", { params: { path: { kind } } }), "Removed.");
  };
  function leave() {
    const name = prompt("This deletes your recipes, videos and messages. Your family loses the recipes you taught. It can't be undone.\n\nType your name to confirm:");
    if (name) void run(() => api.POST("/api/me/delete", { body: { name } })).then((gone) => { if (gone) onSignOut(); });
  }

  return (
    <div className="scroll household">
      <div>
        <h1>{me.name}</h1>
        {error && <p className="error" role="alert">{error}</p>}
        {done && <p className="note" role="status">{done}</p>}
        <section>
          <h2>Signing in</h2>
          {ways && (
            <ul className="people">
              <li>
                <span><strong>Password</strong><span className="soft"><br />{ways.email ? [ways.email, ways.user_id && `user ID ${ways.user_id}`].filter(Boolean).join(", ") : "Not set up"}</span></span>
                <span className="row">
                  {!changing && <button className="quiet" onClick={() => setChanging(true)}>{ways.email ? "Change" : "Set up"}</button>}
                  {ways.email && <button className="quiet danger" disabled={busy} onClick={() => remove("password", "your password")}>Remove</button>}
                </span>
                {changing && (
                  <form className="fields" onSubmit={password}>
                    <LoginFields email={ways.email ?? ""} userId={ways.user_id ?? ""} />
                    {ways.needs_current && <PasswordField label="Your current password" name="current" />}
                    {ways.email && <p className="soft">Your other devices will be signed out.</p>}
                    <div className="row"><button className="primary" disabled={busy}>Save</button><button type="button" className="quiet" onClick={() => setChanging(false)}>Cancel</button></div>
                  </form>
                )}
              </li>
              {(ways.google_offered || ways.google) && (
                <li>
                  <span><strong>Google</strong><span className="soft"><br />{ways.google ?? "Not connected"}</span></span>
                  {ways.google ? <button className="quiet danger" disabled={busy} onClick={() => remove("google", "Google")}>Disconnect</button> : <GoogleButton link label="Connect Google" onError={setError} />}
                </li>
              )}
              <li>
                <span><strong>Devices</strong><span className="soft"><br />{ways.devices === 1 ? "Only this one is signed in" : `${ways.devices} are signed in, including this one`}</span></span>
                {ways.devices > 1 && <button className="quiet" disabled={busy} onClick={() => void run(() => api.POST("/api/account/sign-out-others"), "Your other devices are signed out.")}>Sign out the others</button>}
              </li>
            </ul>
          )}
          <button className="quiet" onClick={() => void run(async () => { await turnOff().catch(() => {}); const r = await api.POST("/api/sign-out"); onSignOut(); return r; })}>Sign out on this device</button>
        </section>
      </div>
      <div>
        <Notifications pushKey={family.push_key} agent={family.agent_name} />
        <section>
          <h2>Your details</h2>
          <form className="fields" key={`${me.name} ${me.relation} ${me.language}`} onSubmit={details}>
            <PersonFields you person={me} />
            <button className="primary" disabled={busy}>Save details</button>
          </form>
        </section>
        {!me.organiser && <section><button className="quiet danger" onClick={leave}>Delete me and everything I added</button></section>}
      </div>
    </div>
  );
}
