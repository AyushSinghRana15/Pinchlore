"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, OFFLINE, problem } from "@/lib/api";
import { type Cook, cook as at, type Places, type PostCard, saving } from "@/lib/social";
import { Dish } from "./Dish";

const VIEWS = [["new", "Newest"], ["top", "Top rated"], ["following", "Following"], ["saved", "Saved"]] as const;
type View = (typeof VIEWS)[number][0];
const EMPTY: Record<View, string> = {
  new: "Nobody has shared a recipe yet. Open one you taught and choose Social to be the first.", top: "Nobody has shared a recipe yet.",
  following: "Follow a cook from one of their recipes, and what they share appears here.", saved: "Recipes your family saves appear here.",
};

/** Recipes from every family that chose to share one. With a cook, only theirs. */
export function Discover({ places, signedIn, cook }: { places: Places; signedIn: boolean; cook?: string }) {
  const [view, setView] = useState<View>("new");
  const [search, setSearch] = useState("");
  const [posts, setPosts] = useState<PostCard[] | null>(null);
  const [more, setMore] = useState(false);
  const [who, setWho] = useState<Cook | null>(null);
  const [error, setError] = useState("");
  const turn = useRef(0); // only the newest answer counts

  const load = useCallback(async (page: number) => {
    const mine = ++turn.current;
    try {
      const { data, error } = await api.GET("/api/social", { params: { query: { search, page, cook, sort: view === "top" ? "top" : "new", show: view === "following" || view === "saved" ? view : "all" } } });
      if (mine !== turn.current) return;
      if (!data) return setError(problem(error));
      setError(""); setMore(data.length === 24);
      setPosts((old) => (page && old ? [...old, ...data.filter((d) => !old.some((o) => o.id === d.id))] : data));
    } catch { if (mine === turn.current) setError(OFFLINE); }
  }, [search, view, cook]);
  useEffect(() => { const wait = setTimeout(() => void load(0), search ? 250 : 0); return () => clearTimeout(wait); }, [load, search]);
  const about = useCallback(() => { if (cook) api.GET("/api/social/cooks/{cook_id}", at(cook)).then(({ data, error }) => { if (data) setWho(data); else setError(problem(error)); }, () => setError(OFFLINE)); }, [cook]);
  useEffect(about, [about]);

  async function save(post: PostCard, on: boolean) {
    const mark = (saved: boolean) => setPosts((all) => all && all.map((p) => (p.id === post.id ? { ...p, saved } : p)));
    mark(on);
    try { const { error } = await saving(post.id, on); if (error) { mark(!on); setError(problem(error)); } } catch { mark(!on); setError(OFFLINE); }
  }

  return (
    <div className="discover">
      {cook ? who && (
        <header className="cook">
          <b className="face" aria-hidden="true">{[...who.name][0]}</b>
          <div><h1>{who.name}</h1><p className="soft">{who.dishes} shared {who.dishes === 1 ? "recipe" : "recipes"}</p></div>
          {signedIn && !who.mine && <Follow cook={who} onChange={about} />}
          <a className="quiet" href={places.all}>All recipes</a>
        </header>
      ) : (
        <header className="heading"><h1>From every kitchen</h1><p className="soft">Recipes families chose to share. Cook one, then tell them how it went.</p></header>
      )}
      <div className="filters">
        <div role="group" aria-label="Show">
          {VIEWS.filter(([v]) => v === "new" || v === "top" || (signedIn && !cook)).map(([v, name]) => <button key={v} className="chip" aria-pressed={view === v} onClick={() => setView(v)}>{name}</button>)}
        </div>
        {!cook && <input type="search" className="search" aria-label="Search shared recipes" placeholder="Search a dish, cook or ingredient" maxLength={80} value={search} onChange={(e) => setSearch(e.target.value)} />}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!posts && !error && <p className="soft">Opening…</p>}
      {posts?.length === 0 && <p>{search ? "Nothing matches that." : EMPTY[view]}</p>}
      <ul className="recipes dishes">{posts?.map((p) => <Dish key={p.id} post={p} places={places} onSave={signedIn ? (on) => void save(p, on) : undefined} />)}</ul>
      {more && <button className="chip" onClick={() => void load(Math.ceil((posts?.length ?? 0) / 24))}>Show more</button>}
    </div>
  );
}

export function Follow({ cook, onChange }: { cook: { id: string; name: string; following: boolean }; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  return <button className="chip" disabled={busy} aria-pressed={cook.following} onClick={async () => {
    setBusy(true);
    try { await (cook.following ? api.DELETE : api.POST)("/api/social/cooks/{cook_id}/follow", at(cook.id)); onChange(); } catch { /* the button stays as it was */ }
    setBusy(false);
  }}>{cook.following ? "Following" : `Follow ${cook.name}`}</button>;
}
