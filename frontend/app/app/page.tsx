"use client";
import { useCallback, useEffect, useState } from "react";
import { Account } from "@/components/Account";
import { Chat } from "@/components/Chat";
import { Home } from "@/components/Home";
import { Library } from "@/components/Library";
import { Manage } from "@/components/Manage";
import { People } from "@/components/People";
import { RecipePage } from "@/components/RecipePage";
import { Discover } from "@/components/social/Discover";
import { SharedRecipe } from "@/components/social/SharedRecipe";
import { Rail } from "@/components/Rail";
import { api, timezone, type Family, type Message, OFFLINE, problem } from "@/lib/api";
import { IN_APP } from "@/lib/social";
import { remember } from "@/lib/here";
import { fetchRecipe, seen } from "@/lib/recipes";
import { turn, within } from "@/lib/turn";

const TABS = [
  ["", "Home", "M3 11l9-7 9 7M5.5 9.5V20h13V9.5M10 20v-6h4v6"],
  ["chat", "Chat", "M4 5h16v11H9l-5 4z"],
  ["recipes", "Recipes", "M3 10h18v4a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6zM8 6V3M12 6V3M16 6V3"],
  ["discover", "Discover", "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM15.5 8.5l-2 5-5 2 2-5z"],
  ["family", "Family", "M8.5 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2 20c0-4 3-6 6.5-6s6.5 2 6.5 6M16 11a3 3 0 1 0-1-5.8M17.5 14.2c2.7.5 4.5 2.5 4.5 5.8"],
  ["manage", "Manage", "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5"],
] as const;
type Tab = (typeof TABS)[number][0] | "account";

type Status = "loading" | "out" | "in" | "failed";

export default function Space() {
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
    if (status === "out") { remember(false); location.replace("/sign-in"); } // a full load also clears everything held in memory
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
  const me = family.members.find((m) => m.id === family.me)!;
  const dish = page.startsWith("dish/") ? page.slice(5) : null, cook = page.startsWith("cook/") ? page.slice(5) : undefined;
  const tab: Tab = dish || cook ? "discover" : recipe || page === "recipes" ? "recipes" : page === "account" ? page : TABS.find(([to]) => to === page && (to !== "manage" || me.organiser))?.[0] ?? "";
  const news = messages.at(-1)?.id;
  return (
    <div className="app">
      <header className="side">
        <a className="brand" href="/"><img src="/icon.svg" alt="" />Pinchlore</a>
        <h2>The {family.name} family</h2>
        <nav className="tabs" aria-label="Your family">
          {TABS.filter(([to]) => to !== "manage" || me.organiser).map(([to, name, icon]) => (
            <a key={to} href={`#${to}`} aria-current={tab === to ? "page" : undefined}>
              {tab === to && <i className="mark" />}
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg><span>{name}</span>
            </a>
          ))}
        </nav>
        <a className="me" href="#account" aria-current={tab === "account" ? "page" : undefined}><b className="face" aria-hidden="true">{[...me.name][0]}</b><span>{me.name}<span className="soft">Your account</span></span></a>
      </header>
      <main className="stage">
        {error && <p className="error notice" role="alert">{error}</p>}
        {recipe ? <RecipePage key={recipe} id={recipe} family={family} news={news} refresh={refresh} />
          : tab === "recipes" ? <Library news={news} />
          : dish ? <div className="scroll"><SharedRecipe key={dish} id={dish} places={IN_APP} /></div>
          : tab === "discover" ? <div className="scroll"><Discover key={cook} places={IN_APP} signedIn cook={cook} /></div>
          : tab === "family" ? <People family={family} />
          : tab === "manage" ? <Manage family={family} news={news} refresh={refresh} onSignOut={() => setStatus("out")} />
          : tab === "account" ? <Account family={family} refresh={refresh} onSignOut={() => setStatus("out")} />
          : tab === "chat" ? <Chat messages={messages} family={family} refresh={refresh} />
          : <Home messages={messages} family={family} refresh={refresh} />}
      </main>
      {tab === "chat" && <Rail family={family} news={news} />}
    </div>
  );
}
