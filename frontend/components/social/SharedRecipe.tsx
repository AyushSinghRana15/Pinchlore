"use client";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { api, OFFLINE, problem } from "@/lib/api";
import { ON_SITE, picture, type Places, type Post, post as at, saving } from "@/lib/social";
import { Follow } from "./Discover";
import { StarPicker, Stars } from "./Stars";

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const day = (s: string) => new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export function SharedRecipe({ id, places }: { id: string; places: Places }) {
  const [post, setPost] = useState<Post | null>(null);
  const [name, setName] = useState<string | null>(null); // this person's public name, once they have one
  const [stars, setStars] = useState(0);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const video = useRef<HTMLVideoElement>(null);

  const load = useCallback(async () => {
    try {
      const { data, error } = await api.GET("/api/social/{post_id}", at(id));
      if (!data) { setPost(null); return setError(problem(error)); }
      setPost(data); setStars(data.my_stars ?? 0);
      if (data.signed_in) setName((await api.GET("/api/social/me")).data?.name ?? "");
    } catch { setError(OFFLINE); }
  }, [id]);
  useEffect(() => { void load(); }, [load]);

  async function act(work: () => Promise<{ error?: unknown }>, said = "") {
    setBusy(true); setError(""); setDone("");
    try { const { error } = await work(); if (error) setError(problem(error)); else { setDone(said); await load(); } } catch { setError(OFFLINE); }
    setBusy(false);
  }
  function rate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!stars) return setError("Choose how many stars first.");
    const form = new FormData(event.currentTarget);
    void act(() => api.PUT("/api/social/{post_id}/rating", { ...at(id), body: { stars, body: String(form.get("body")), name: name ? null : String(form.get("name")) } }), "Thank you. Your rating is there for everyone to see.");
  }
  function report(rating_id?: string) {
    const reason = prompt("What's wrong with it? Whoever runs Pinchlore will read this. The cook won't see that it came from you.");
    if (reason?.trim()) void act(() => api.POST("/api/social/{post_id}/report", { ...at(id), body: { reason, rating_id } }), "Thank you. It will be checked.");
  }
  async function pass() {
    const url = `${location.origin}${ON_SITE.dish(id)}`;
    try { if (navigator.share) await navigator.share({ title: post!.title, url }); else { await navigator.clipboard.writeText(url); setDone("Link copied."); } } catch { /* closed without sharing */ }
  }

  if (!post) return <div>{error ? <><p role="alert">{error}</p><a className="quiet" href={places.all}>All shared recipes</a></> : <p className="soft">Opening…</p>}</div>;
  const { guide } = post, own = post.reviews.find((r) => r.mine);
  const jump = (to: number) => { if (video.current) { video.current.currentTime = to; void video.current.play(); video.current.scrollIntoView({ block: "nearest", behavior: "smooth" }); } };
  return (
    <article className="recipe shared">
      <a className="quiet" href={places.all}>All shared recipes</a>
      <h1>{guide.title}</h1>
      <div className="row">
        <a className="by" href={places.cook(post.cook_id)}><b className="face" aria-hidden="true">{[...post.cook][0]}</b>{post.cook}</a>
        <Stars stars={post.stars} ratings={post.ratings} />
        {post.signed_in && !post.mine && <Follow cook={{ id: post.cook_id, name: post.cook, following: post.following }} onChange={() => void load()} />}
        {post.signed_in && !post.ours && <button className="chip" aria-pressed={post.saved} disabled={busy} onClick={() => void act(() => saving(id, !post.saved), post.saved ? "" : "Saved for your family, under Recipes.")}>{post.saved ? "Saved" : "Save"}</button>}
        <button className="chip" onClick={() => void pass()}>Send to someone</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {done && <p className="note" role="status">{done}</p>}
      <p>{guide.summary}</p>
      <div className="spread">
        <div className="look">
          {post.video ? <video ref={video} style={{ viewTransitionName: `post-${id}` }} controls playsInline preload="metadata" poster={post.picture ? picture(id) : undefined} src={`/api/social/${id}/video`} aria-label={`${post.cook} making ${guide.title}`} />
            : post.picture && <img className="big" style={{ viewTransitionName: `post-${id}` }} src={picture(id)} alt="" />}
          {guide.ingredients.length > 0 && <><h2>Ingredients</h2><ul className="ticks">{guide.ingredients.map((x, i) => <li key={i}><label><input type="checkbox" /><span><strong>{x.name}</strong>{x.amount && `: ${x.amount}`}</span></label></li>)}</ul></>}
          {guide.tools.length > 0 && <><h2>Tools</h2><ul>{guide.tools.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
        </div>
        <div className="do">
          <h2>Steps</h2>
          <ol className="steps">{guide.steps.map((s, i) => (
            <li key={i}>{s.text}{s.done_when && <p className="soft">Ready when: {s.done_when}</p>}
              {post.video && s.video_seconds != null && <button className="quiet" onClick={() => jump(s.video_seconds!)}>Watch at {clock(s.video_seconds)}</button>}</li>
          ))}</ol>
          {guide.tips.length > 0 && <><h2>Tips</h2><ul>{guide.tips.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
          {guide.not_known.length > 0 && <><h2>Still a mystery</h2><ul>{guide.not_known.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
        </div>
      </div>

      <section className="reviews">
        <h2>How it went for others</h2>
        {!post.signed_in ? <p>Cooked it? <a href="/sign-in">Sign in</a> or <a href="/start">start your family</a> to rate it and save it.</p>
          : post.ours ? <p className="soft">Ratings come from other families.</p>
          : (
            <form className="fields" onSubmit={rate} key={`${own?.id} ${name}`}>
              <StarPicker value={stars} onChange={setStars} />
              <label>What did you change, or what surprised you?<textarea name="body" rows={2} maxLength={500} defaultValue={own?.body} /></label>
              {name === "" && <label>Your public name<input name="name" required maxLength={40} aria-describedby="public-name" /></label>}
              {name === "" && <p className="soft" id="public-name">Everyone sees this beside your ratings. Your family&apos;s name is never shown.</p>}
              <div className="row"><button className="primary" disabled={busy}>{own ? "Update my rating" : "Post my rating"}</button>
                {own && <button type="button" className="quiet danger" disabled={busy} onClick={() => void act(() => api.DELETE("/api/social/{post_id}/rating", at(id)))}>Delete it</button>}</div>
            </form>
          )}
        <ul className="said-list">
          {post.reviews.map((r) => (
            <li key={r.id}>
              <div className="row"><strong>{r.cook}{r.mine && " (you)"}</strong><span className="stars" aria-label={`${r.stars} of 5 stars`}>{"★".repeat(r.stars)}<i>{"★".repeat(5 - r.stars)}</i></span><span className="soft">{day(r.created_at)}</span></div>
              {r.body && <p>{r.body}</p>}
              {post.signed_in && !r.mine && <button className="quiet" onClick={() => report(r.id)}>Report</button>}
            </li>
          ))}
        </ul>
        {post.signed_in && !post.ours && <button className="quiet" onClick={() => report()}>Report this recipe</button>}
      </section>
    </article>
  );
}
