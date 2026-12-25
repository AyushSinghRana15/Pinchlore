"use client";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { api, type Family, type Managed, OFFLINE, type Overview, problem } from "@/lib/api";
import { PersonFields, readPerson } from "./PersonFields";
import { Spending } from "./Spending";

const size = (bytes: number) => (bytes < 1e6 ? `${Math.ceil(bytes / 1e3)} KB` : bytes < 1e9 ? `${Math.round(bytes / 1e6)} MB` : `${(bytes / 1e9).toFixed(1)} GB`);
const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** Only for organisers: people, settings and costs. It never shows chats or unfinished recipes. */
export function Manage({ family, news, refresh, onSignOut }: { family: Family; news?: number; refresh: () => Promise<void>; onSignOut: () => void }) {
  const [seen, setSeen] = useState<Overview | null>(null);
  const [invite, setInvite] = useState<{ name: string; link: string } | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState("");

  const load = useCallback(() => api.GET("/api/admin").then(({ data, error }) => { if (data) setSeen(data); else setError(problem(error)); }, () => setError(OFFLINE)), []);
  useEffect(() => { void load(); }, [load, news, family.members.length]);

  async function run(work: () => Promise<{ error?: unknown }>, said = "") {
    setBusy(true); setError(""); setDone(""); setCopied(false);
    let good = false;
    try {
      const { error } = await work();
      if (error) setError(problem(error)); else { good = true; setDone(said); await Promise.all([load(), refresh()]); }
    } catch { setError(OFFLINE); }
    setBusy(false);
    return good;
  }
  const on = (m: Managed) => ({ params: { path: { member_id: m.id } } });

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget, person = readPerson(new FormData(form));
    void run(async () => {
      const r = await api.POST("/api/members", { body: person });
      if (r.data) { setInvite({ name: person.name, link: r.data.link }); form.reset(); }
      return r;
    });
  }
  function newLink(m: Managed) {
    const signOut = m.devices > 0 && confirm(`Was ${m.name}'s old phone lost or replaced?\n\nOK signs out their other devices. Cancel keeps them signed in.`);
    void run(async () => {
      const r = await api.POST("/api/members/{member_id}/invite", { ...on(m), body: { sign_out_devices: signOut } });
      if (r.data) setInvite({ name: m.name, link: r.data.link });
      return r;
    });
  }
  async function edit(event: FormEvent<HTMLFormElement>, m: Managed) {
    event.preventDefault();
    const person = readPerson(new FormData(event.currentTarget));
    if (await run(() => api.POST("/api/admin/members/{member_id}", { ...on(m), body: person }), "Saved.")) setEditing("");
  }
  function promote(m: Managed) {
    if (confirm(`Make ${m.name} an organiser too?\n\nThey can invite and remove people, change settings, and delete the family's space. You can't undo this for them: they would have to step down.`))
      void run(() => api.POST("/api/admin/members/{member_id}/organiser", on(m)), `${m.name} is now an organiser.`);
  }
  function lock(m: Managed) {
    if (confirm(`Take away ${m.name}'s access?\n\nThey're signed out everywhere, and their password and Google sign-in stop working. Their recipes stay. A new link lets them back in.`))
      void run(() => api.POST("/api/admin/members/{member_id}/lock", on(m)), `${m.name} can't get in until you send a new link.`);
  }
  function remove(m: Managed) {
    const name = prompt(`This deletes ${m.name}, ${count(m.recipes, "recipe")} they taught, and all their videos and messages. It can't be undone.\n\nTo keep the recipes, cancel and use "Take away access" instead.\n\nType their name to confirm:`);
    if (name) void run(() => api.POST("/api/admin/members/{member_id}/remove", { ...on(m), body: { name } }), `${m.name} was removed.`);
  }
  function settings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run(() => api.POST("/api/admin/family", { body: { name: String(form.get("family")), agent_name: String(form.get("agent")) } }), "Saved.");
  }
  async function stepDown() {
    if (confirm("Stop being an organiser?\n\nYou stay in the family and keep your recipes. Another organiser can make you one again.") && await run(() => api.POST("/api/admin/step-down").then((r) => { if (!r.error) location.hash = ""; return r; }))) return;
  }
  function deleteFamily() {
    const name = prompt(`This deletes every recipe, video and message in the ${family.name} family, for everyone. It can't be undone.\n\nType the family name to confirm:`);
    if (!name) return;
    setBusy(true); setError("");
    api.POST("/api/family/delete", { body: { name } }).then(({ error }) => { if (error) { setError(problem(error)); setBusy(false); } else onSignOut(); }, () => { setError(OFFLINE); setBusy(false); });
  }

  const state = (m: Managed) => [
    m.organiser && "Organiser", m.devices ? `signed in on ${count(m.devices, "device")}` : m.link_until ? "link sent, not opened yet" : "not signed in",
    m.recipes > 0 && count(m.recipes, "recipe"), m.waiting > 0 && `${count(m.waiting, "request")} waiting`,
  ].filter(Boolean).join(", ").replace(/^./, (c) => c.toUpperCase());

  return (
    <div className="scroll manage">
      <div className="heading"><h1>Manage the family</h1></div>
      {error && <p className="error" role="alert">{error}</p>}
      {done && <p className="note" role="status">{done}</p>}
      {seen && (
        <dl className="tiles">
          <div><dt>People</dt><dd>{seen.members.length}</dd></div>
          <div><dt>Recipes saved</dt><dd>{seen.recipes}</dd></div>
          <div><dt>Requests waiting</dt><dd>{seen.waiting}</dd></div>
          <div><dt>{count(seen.recordings, "recording")}</dt><dd>{size(seen.bytes)}</dd></div>
        </dl>
      )}
      <div className="household">
        <div>
          {invite && (
            <section className="invite" aria-live="polite">
              <h2>Send this link to {invite.name}</h2>
              <p className="soft">It works once, for 7 days. Only share it with {invite.name}: whoever opens it signs in as them.</p>
              <code>{invite.link}</code>
              <div>
                <button className="quiet" onClick={() => navigator.clipboard.writeText(invite.link).then(() => setCopied(true), () => setError("Couldn't copy. Select the link and copy it yourself."))}>{copied ? "Copied" : "Copy link"}</button>
                <button className="quiet" onClick={() => setInvite(null)}>Done</button>
              </div>
            </section>
          )}
          <h2>People</h2>
          <ul className="people">
            {seen?.members.map((m) => (
              <li key={m.id}>
                <span><strong>{m.name}</strong>{m.id === family.me && " (you)"}<span className="soft"><br />{state(m)}</span></span>
                {m.id !== family.me && (
                  <details className="more" name="person">
                    <summary aria-label={`Options for ${m.name}`}>Options</summary>
                    <div>
                      <button className="quiet" disabled={busy} onClick={() => newLink(m)}>New sign-in link</button>
                      <button className="quiet" onClick={() => setEditing(editing === m.id ? "" : m.id)}>Edit details</button>
                      {!m.organiser && <>
                        <button className="quiet" disabled={busy} onClick={() => promote(m)}>Make organiser</button>
                        <button className="quiet" disabled={busy} onClick={() => lock(m)}>Take away access</button>
                        <button className="quiet danger" disabled={busy} onClick={() => remove(m)}>Remove and delete</button>
                      </>}
                    </div>
                    {editing === m.id && <form className="fields" onSubmit={(e) => void edit(e, m)}><PersonFields you={false} person={m} /><button className="primary" disabled={busy}>Save details</button></form>}
                  </details>
                )}
              </li>
            ))}
          </ul>
          <form className="fields" onSubmit={add}>
            <h2>Invite someone</h2>
            <PersonFields you={false} />
            <button className="primary" disabled={busy}>Make invite link</button>
          </form>
        </div>
        <div>
          {seen && <Spending days={seen.days} spent={seen.spent} limit={seen.limit} practice={family.practice} />}
          <section>
            <h2>Family settings</h2>
            <form className="fields" key={`${family.name} ${family.agent_name}`} onSubmit={settings}>
              <label>Family name<input name="family" required maxLength={80} defaultValue={family.name} /></label>
              <label>Your helper&apos;s name<input name="agent" required maxLength={80} defaultValue={family.agent_name} /></label>
              <button className="primary" disabled={busy}>Save settings</button>
            </form>
          </section>
          <section>
            <h2>What you can&apos;t see</h2>
            <p className="soft">Chats, unfinished recipes and people&apos;s own tries stay private, even from organisers.</p>
          </section>
          <section>
            <button className="quiet" disabled={busy} onClick={() => void stepDown()}>Stop being an organiser</button><br />
            <button className="quiet danger" disabled={busy} onClick={deleteFamily}>Delete the whole family space</button>
          </section>
        </div>
      </div>
    </div>
  );
}
