"use client";
import { useCallback, useEffect, useState } from "react";
import { Chat } from "@/components/Chat";
import { Library } from "@/components/Library";
import { People } from "@/components/People";
import { RecipePage } from "@/components/RecipePage";
import { Rail } from "@/components/Rail";
import { api, timezone, type Family, type Message, OFFLINE, problem } from "@/lib/api";
import { remember } from "@/lib/here";
import { fetchRecipe, seen } from "@/lib/recipes";
import { turn, within } from "@/lib/turn";

const TABS = [
  ["", "Chat", "M4 5h16v11H9l-5 4z"],
  ["recipes", "Recipes", "M3 10h18v4a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6zM8 6V3M12 6V3M16 6V3"],
  ["family", "Family", "M8.5 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2 20c0-4 3-6 6.5-6s6.5 2 6.5 6M16 11a3 3 0 1 0-1-5.8M17.5 14.2c2.7.5 4.5 2.5 4.5 5.8"],
] as const;

type Status = "loading" | "out" | "in" | "failed";

export default function Home() {
  const [status, setStatus] = useState<Status>("loading");
  const [family, setFamily] = useState<Family | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [page, setPage] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [f, m] = await Promise.all([api.GET("/api/family"), api.GET("/api/messages")]);
      if (f.response.status === 401) return setStatus("out");
      if (!f.data || !m.data) throw new Error(problem(f.error ?? m.error));
      setFamily(f.data); setMessages(m.data); setStatus("in"); setError("");
    } catch (e) {
      setError(e instanceof TypeError || !(e instanceof Error) ? OFFLINE : e.message);
      setStatus((s) => (s === "loading" ? "failed" : s));
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);
  // The address says which page is open, so a phone's back button works.
  useEffect(() => {
    const read = () => location.hash.slice(1);
    const go = async () => {
      const to = read(), id = to.startsWith("recipe/") && to.slice(7);
      if (id && !seen.recipes.has(id)) await within(fetchRecipe(id), 500); // so the picture can grow into the video
      if (read() === to) turn(() => setPage(to));
    };
    setPage(read()); addEventListener("hashchange", go);
    return () => removeEventListener("hashchange", go);
  }, []);
  const signedIn = status === "in";
  useEffect(() => {
    if (status === "in") remember(true);
    if (status === "out") { remember(false); location.replace("/start"); } // a full load also clears everything held in memory
  }, [status]);
  // Keeps reminders in this person's daytime, wherever they are.
  useEffect(() => { if (signedIn) api.POST("/api/me", { body: { timezone: timezone() } }).catch(() => {}); }, [signedIn]);
  useEffect(() => {
    if (!signedIn) return;
    const events = new EventSource("/api/events");
    events.onmessage = () => void refresh();
    events.onerror = () => void refresh(); // also notices being signed out from elsewhere
    return () => events.close();
  }, [signedIn, refresh]);

  if (status === "loading" || status === "out") return <main className="card-page"><p>Opening…</p></main>;
  if (status === "failed") return <main className="card-page"><p className="error" role="alert">{error}</p><button className="primary" onClick={() => void refresh()}>Try again</button></main>;
  if (!family) return null;

  const recipe = page.startsWith("recipe/") ? page.slice(7) : null;
  const tab = recipe || page === "recipes" ? "recipes" : page === "family" ? "family" : "";
  const about = { "": `Your private chat with ${family.agent_name}, your family's AI helper`, recipes: "Everything your family has taught", family: "Everyone in your family's space" };
  return (
    <div className="app">
      <header className="side">
        <a className="brand" href="/"><img src="/icon.svg" alt="" />Pinchlore</a>
        <div><h2>The {family.name} family</h2><p className="soft about">{about[tab]}</p></div>
        <nav className="tabs" aria-label="Your family">
          {TABS.map(([to, name, icon]) => (
            <a key={to} href={`#${to}`} aria-current={tab === to ? "page" : undefined}>
              {tab === to && <i className="mark" />}
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg><span>{name}</span>
            </a>
          ))}
        </nav>
        <p className="soft me">You&apos;re here as {family.members.find((m) => m.id === family.me)?.name}</p>
      </header>
      <main className="stage">
        {error && <p className="error notice" role="alert">{error}</p>}
        {recipe ? <RecipePage key={recipe} id={recipe} family={family} news={messages.at(-1)?.id} refresh={refresh} />
          : tab === "recipes" ? <Library news={messages.at(-1)?.id} />
          : tab === "family" ? <People family={family} refresh={refresh} onSignOut={() => setStatus("out")} />
          : <Chat messages={messages} family={family} refresh={refresh} />}
      </main>
      {tab === "" && <Rail family={family} news={messages.at(-1)?.id} />}
    </div>
  );
}
