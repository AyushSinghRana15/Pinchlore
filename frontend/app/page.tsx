"use client";
import { useCallback, useEffect, useState } from "react";
import { Chat } from "@/components/Chat";
import { Library } from "@/components/Library";
import { People } from "@/components/People";
import { RecipePage } from "@/components/RecipePage";
import { StartFamily } from "@/components/StartFamily";
import { api, timezone, type Family, type Message, OFFLINE, problem } from "@/lib/api";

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
    const read = () => setPage(location.hash.slice(1));
    read(); addEventListener("hashchange", read);
    return () => removeEventListener("hashchange", read);
  }, []);
  const signedIn = status === "in";
  // Keeps reminders in this person's daytime, wherever they are.
  useEffect(() => { if (signedIn) api.POST("/api/me", { body: { timezone: timezone() } }).catch(() => {}); }, [signedIn]);
  useEffect(() => {
    if (!signedIn) return;
    const events = new EventSource("/api/events");
    events.onmessage = () => void refresh();
    events.onerror = () => void refresh(); // also notices being signed out from elsewhere
    return () => events.close();
  }, [signedIn, refresh]);

  if (status === "loading") return <main className="card-page"><p>Opening…</p></main>;
  if (status === "failed") return <main className="card-page"><p className="error" role="alert">{error}</p><button className="primary" onClick={() => void refresh()}>Try again</button></main>;
  if (status === "out" || !family) return <StartFamily onDone={() => { location.hash = "family"; void refresh(); }} />;

  const recipe = page.startsWith("recipe/") ? page.slice(7) : null;
  const tab = recipe || page === "recipes" ? "recipes" : page === "family" ? "family" : "";
  const about = { "": `Your private chat with ${family.agent_name}, your family's AI helper`, recipes: "Everything your family has taught", family: "Everyone in your family's space" };
  return (
    <div className="app">
      <header>
        <h2>The {family.name} family</h2>
        <p className="soft">{about[tab]}</p>
        <nav className="tabs">
          {([["", "Chat"], ["recipes", "Recipes"], ["family", "Family"]] as const).map(([to, name]) => (
            <a key={to} href={`#${to}`} aria-current={tab === to ? "page" : undefined}>{name}</a>
          ))}
        </nav>
      </header>
      {error && <p className="error notice" role="alert">{error}</p>}
      {recipe ? <RecipePage key={recipe} id={recipe} family={family} news={messages.at(-1)?.id} refresh={refresh} />
        : tab === "recipes" ? <Library news={messages.at(-1)?.id} />
        : tab === "family" ? <People family={family} refresh={refresh} onSignOut={() => { setFamily(null); setMessages([]); setStatus("out"); location.hash = ""; }} />
        : <Chat messages={messages} family={family} refresh={refresh} />}
    </div>
  );
}
