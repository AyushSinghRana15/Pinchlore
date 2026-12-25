"use client";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, type Family, type Message, OFFLINE, problem, recording } from "@/lib/api";
import { seen } from "@/lib/recipes";
import { newId, send } from "@/lib/send";
import { Tilt } from "./Tilt";

const LATER = "pinchlore-login-later";
const greeting = () => { const h = new Date().getHours(); return h < 5 ? "Hello" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; };
const later = () => { try { return localStorage.getItem(LATER) === "1"; } catch { return false; } };

/** The first screen: ask for a dish, see what's waiting, and open the newest recipes. */
export function Home({ family, messages, refresh }: { family: Family; messages: Message[]; refresh: () => Promise<void> }) {
  const me = family.members.find((m) => m.id === family.me)!, agent = family.agent_name;
  const [recipes, setRecipes] = useState(seen.list);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [noLogin, setNoLogin] = useState(false);
  const attempt = useRef<{ body: string; id: string } | null>(null);
  const said = messages.findLast((m) => m.sender === "agent"), others = family.members.filter((m) => m.id !== me.id);

  useEffect(() => {
    api.GET("/api/recipes", { params: { query: { search: "" } } }).then(({ data }) => { if (data) { seen.list = data; setRecipes(data); } }, () => {});
  }, [messages.length]);
  useEffect(() => { if (!later()) api.GET("/api/account").then(({ data }) => setNoLogin(!!data && !data.email && !data.google), () => {}); }, []);

  async function ask(event: FormEvent) {
    event.preventDefault();
    const body = text.trim();
    if (!body || busy) return;
    if (attempt.current?.body !== body) attempt.current = { body, id: newId() };
    setBusy(true); setError("");
    try {
      const { error } = await send(body, attempt.current.id);
      if (!error) { await refresh(); location.hash = "chat"; return; }
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  return (
    <div className="scroll home">
      <section className="hello">
        <a className="face" href="#account" aria-label="Your account">{[...me.name][0]}</a>
        <h1>{greeting()}, {me.name}</h1>
        <form onSubmit={ask}>
          <input aria-label="Which dish would you like to learn?" placeholder={others.length ? `Ask for ${others[0].name}'s best dish` : "Which dish would you like to learn?"} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} />
          <button className="primary" disabled={busy}>Ask {agent}</button>
        </form>
        {error && <p className="error" role="alert">{error}</p>}
      </section>

      <div className="cards">
        {family.video_wanted && (
          <a className="card wanted" href="#chat"><strong>Someone would love your {family.video_wanted.dish}</strong><span>Film it next time you cook, or tell {agent} in words.</span></a>
        )}
        {said && <a className="card" href="#chat"><strong>{agent} said</strong><span className="lines">{said.body}</span></a>}
        {me.organiser && others.length === 0 && (
          <a className="card wanted" href="#manage"><strong>Invite your first relative</strong><span>Make a personal link and send it however you usually talk.</span></a>
        )}
        {noLogin && (
          <div className="card">
            <strong>Set up a way back in</strong><span>Choose a password{" "}or connect Google, so a lost phone never locks you out.</span>
            <span className="row"><a className="quiet" href="#account">Set it up</a><button className="quiet" onClick={() => { try { localStorage.setItem(LATER, "1"); } catch { /* private browsing */ } setNoLogin(false); }}>Not now</button></span>
          </div>
        )}
      </div>

      <section>
        <div className="heading"><h2>Newest recipes</h2>{!!recipes?.length && <a className="quiet" href="#recipes">See all</a>}</div>
        {recipes?.length === 0 && <p className="soft">Nothing yet. Ask for a dish above, and say who makes it.</p>}
        <ul className="recipes">
          {recipes?.slice(0, 4).map((r) => (
            <li key={r.id}><Tilt by={12}><a href={`#recipe/${r.id}`}>
              {r.poster ? <img src={recording(r.poster, "poster")} alt="" style={{ viewTransitionName: `dish-${r.id}` }} /> : <span className="no-video">Told in words</span>}
              <strong>{r.title}</strong>
              <span className="soft">{r.mine ? "Taught by you" : `Taught by ${r.teacher}`}</span>
            </a></Tilt></li>
          ))}
        </ul>
      </section>
    </div>
  );
}
