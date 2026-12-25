"use client";
import { type FormEvent, useState } from "react";
import { api, type Family, OFFLINE, problem } from "@/lib/api";
import { turnOff } from "@/lib/push";
import { Notifications } from "./Notifications";
import { PersonFields, readPerson } from "./PersonFields";

export function People({ family, refresh, onSignOut }: { family: Family; refresh: () => Promise<void>; onSignOut: () => void }) {
  const [invite, setInvite] = useState<{ name: string; link: string } | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const organiser = family.members.find((m) => m.id === family.me)?.organiser;

  async function run(work: () => Promise<void>) {
    setBusy(true); setError(""); setCopied(false);
    try { await work(); } catch { setError(OFFLINE); }
    setBusy(false);
  }
  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget, person = readPerson(new FormData(form));
    void run(async () => {
      const { data, error } = await api.POST("/api/members", { body: person });
      if (!data) return setError(problem(error));
      setInvite({ name: person.name, link: data.link }); form.reset(); await refresh();
    });
  }
  function leave() {
    const name = prompt(organiser
      ? `This deletes every recipe, video and message in the ${family.name} family, for everyone. It can't be undone.\n\nType the family name to confirm:`
      : "This deletes your recipes, videos and messages. Your family loses the recipes you taught. It can't be undone.\n\nType your name to confirm:");
    if (!name) return;
    void run(async () => {
      const { error } = await api.POST(organiser ? "/api/family/delete" : "/api/me/delete", { body: { name } });
      if (error) setError(problem(error)); else onSignOut();
    });
  }
  function reinvite(id: string, name: string, joined: boolean) {
    const signOut = joined && confirm(`Was ${name}'s old phone lost or replaced?\n\nOK signs out their other devices. Cancel keeps them signed in.`);
    void run(async () => {
      const { data, error } = await api.POST("/api/members/{member_id}/invite", { params: { path: { member_id: id } }, body: { sign_out_devices: signOut } });
      if (!data) return setError(problem(error));
      setInvite({ name, link: data.link }); await refresh();
    });
  }

  return (
    <div className="scroll household">
      <div>
      {error && <p className="error" role="alert">{error}</p>}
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
      <ul className="people">
        {family.members.map((m) => (
          <li key={m.id}>
            <span>
              <strong>{m.name}</strong>{m.id === family.me && " (you)"}
              <span className="soft"><br />{[m.relation, m.language, m.organiser ? "Organiser" : m.joined ? "" : "Not joined yet"].filter(Boolean).join(", ")}</span>
            </span>
            {organiser && m.id !== family.me && <button className="quiet" disabled={busy} onClick={() => reinvite(m.id, m.name, m.joined)}>New link</button>}
          </li>
        ))}
      </ul>
      {organiser && (
        <form className="fields" onSubmit={add}>
          <h2>Invite someone</h2>
          <PersonFields you={false} />
          <button className="primary" disabled={busy}>Make invite link</button>
        </form>
      )}
      </div>
      <div>
      <Notifications pushKey={family.push_key} agent={family.agent_name} />
      <section>
        <h2>Your account</h2>
        <button className="quiet" onClick={() => void run(async () => { await turnOff().catch(() => {}); await api.POST("/api/sign-out"); onSignOut(); })}>Sign out on this device</button>
        <br />
        <button className="quiet danger" onClick={leave}>{organiser ? "Delete the whole family space" : "Delete me and everything I added"}</button>
      </section>
      </div>
    </div>
  );
}
