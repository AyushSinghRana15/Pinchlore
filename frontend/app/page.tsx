"use client";
import { useCallback, useEffect, useState } from "react";
import { Chat } from "@/components/Chat";
import { People } from "@/components/People";
import { StartFamily } from "@/components/StartFamily";
import { api, timezone, type Family, type Message, OFFLINE, problem } from "@/lib/api";

type Status = "loading" | "out" | "in" | "failed";

export default function Home() {
  const [status, setStatus] = useState<Status>("loading");
  const [family, setFamily] = useState<Family | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [tab, setTab] = useState<"chat" | "people">("chat");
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
  if (status === "out" || !family) return <StartFamily onDone={() => { setTab("people"); void refresh(); }} />;

  return (
    <div className="app">
      <header>
        <h2>The {family.name} family</h2>
        <p className="soft">{tab === "chat" ? `Your private chat with ${family.agent_name}, your family's AI helper` : "Everyone in your family's space"}</p>
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={tab === "chat"} onClick={() => setTab("chat")}>Chat</button>
          <button role="tab" aria-selected={tab === "people"} onClick={() => setTab("people")}>Family</button>
        </div>
      </header>
      {error && <p className="error notice" role="alert">{error}</p>}
      {tab === "chat"
        ? <Chat messages={messages} agent={family.agent_name} practice={family.practice} refresh={refresh} />
        : <People family={family} refresh={refresh} onSignOut={() => { setFamily(null); setMessages([]); setStatus("out"); }} />}
    </div>
  );
}
