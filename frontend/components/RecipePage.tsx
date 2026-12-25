"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Family, type Guide, OFFLINE, problem, type Recipe, recording } from "@/lib/api";
import { fetchRecipe, seen } from "@/lib/recipes";
import { turn } from "@/lib/turn";
import { GuideEditor } from "./GuideEditor";
import { Clip } from "./Clip";
import { Sharing } from "./social/Sharing";
import { VideoButton } from "./VideoButton";

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const day = (s: string) => new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export function RecipePage({ id, family, news, refresh }: { id: string; family: Family; news?: number; refresh: () => Promise<void> }) {
  const [recipe, setRecipe] = useState<Recipe | null>(seen.recipes.get(id) ?? null);
  const [old, setOld] = useState<{ id: number; guide: Guide } | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const video = useRef<HTMLVideoElement>(null);

  const load = useCallback(async () => {
    try {
      const { data, error } = await fetchRecipe(id);
      if (data) { setRecipe(data); setError(""); } else { setRecipe(null); setError(problem(error)); }
    } catch { setError(OFFLINE); }
  }, [id]);
  useEffect(() => { void load(); }, [load, news]);

  if (!recipe) return <div className="scroll">{error ? <><p role="alert">{error}</p><a className="quiet" href="#recipes">All recipes</a></> : <p className="soft">Opening…</p>}</div>;
  if (editing) return <GuideEditor recipe={recipe} onDone={async (saved) => { if (saved) await load(); turn(() => setEditing(false)); }} />;

  const guide = old?.guide ?? recipe.guide;
  const flagged = (line: string) => !old && recipe.check.includes(line);
  const mark = <em className="check">please check</em>;
  function jump(to: number) { if (video.current) { video.current.currentTime = to; void video.current.play(); video.current.scrollIntoView({ block: "nearest", behavior: "smooth" }); } }
  async function act(work: () => Promise<{ error?: unknown }>, done: () => void) {
    setError("");
    try { const { error } = await work(); if (error) setError(problem(error)); else done(); } catch { setError(OFFLINE); }
  }
  async function showVersion(version: number) {
    await act(async () => {
      const r = await api.GET("/api/recipes/{recipe_id}/versions/{version_id}", { params: { path: { recipe_id: id, version_id: version } } });
      if (r.data) setOld(version === recipe!.version ? null : { id: version, guide: r.data });
      return r;
    }, () => {});
  }

  return (
    <article className="scroll recipe">
      <a className="quiet" href="#recipes">All recipes</a>
      <h1>{guide.title}</h1>
      <p className="soft">Taught by {recipe.mine ? "you" : recipe.teacher}</p>
      <p>{guide.summary}</p>
      {old && <p className="note">You&apos;re reading an older version. <button className="quiet" onClick={() => setOld(null)}>Back to the newest</button></p>}
      {recipe.mine && !old && recipe.check.length > 0 && (
        <p className="note">Some amounts weren&apos;t in your own words, so they&apos;re marked &quot;please check&quot;. Correct the recipe or save it as it is to confirm them.</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="spread">
      <div className="look">
      {recipe.lesson && <video ref={video} style={{ viewTransitionName: `dish-${id}` }} controls playsInline preload="metadata" poster={recording(recipe.lesson, "poster")} src={recording(recipe.lesson)} aria-label={`${recipe.teacher} making ${recipe.dish}`} />}

      {guide.ingredients.length > 0 && <><h2>Ingredients</h2>
        <ul>{guide.ingredients.map((x, i) => <li key={i}><strong>{x.name}</strong>{x.amount && `: ${x.amount}`} {x.amount && flagged(`${x.name}: ${x.amount}`) && mark}</li>)}</ul></>}
      {guide.tools.length > 0 && <><h2>Tools</h2><ul>{guide.tools.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
      </div>
      <div className="do">
      <h2>Steps</h2>
      <ol className="steps">
        {guide.steps.map((s, i) => (
          <li key={i}>
            {s.text} {flagged(s.text) && mark}
            {s.done_when && <p className="soft">Ready when: {s.done_when} {flagged(s.done_when) && mark}</p>}
            {recipe.lesson && s.video_seconds !== null && s.video_seconds !== undefined && <button className="quiet" onClick={() => jump(s.video_seconds!)}>Watch at {clock(s.video_seconds)}</button>}
          </li>
        ))}
      </ol>
      {guide.tips.length > 0 && <><h2>{recipe.mine ? "Your" : `${recipe.teacher}'s`} tips</h2><ul>{guide.tips.map((x, i) => <li key={i}>{x} {flagged(x) && mark}</li>)}</ul></>}
      {guide.not_known.length > 0 && <><h2>Still a mystery</h2><p className="soft">Nobody has said, so nothing was guessed. Ask in the chat to find out.</p><ul>{guide.not_known.map((x, i) => <li key={i}>{x}</li>)}</ul></>}

      {recipe.told.length > 0 && <><h2>In {recipe.mine ? "your" : `${recipe.teacher}'s`} own words</h2>
        <dl>{recipe.told.map((t, i) => <div key={i}><dt>{t.asked_by ? `${t.asked_by}: ` : ""}{t.question}</dt><dd>{t.answer}</dd></div>)}</dl></>}

      {!recipe.mine && (
        <section>
          <h2>Your turn</h2>
          <p className="soft">Film yourself making it. {family.agent_name} compares it with {recipe.teacher}&apos;s and shows you what was different. Only you see it, unless you ask {recipe.teacher} about it.</p>
          <VideoButton kind="attempt" recipe={id} label="Send a video of my try" family={family} refresh={async () => { await refresh(); await load(); }} />
          {recipe.attempts.map((a, n) => (
            <div key={a.id} className="attempt">
              <h3>{day(a.created_at)}</h3>
              {a.state === "failed" ? <p className="soft">That video couldn&apos;t be used.</p>
                : !a.compared ? <p className="soft">{family.agent_name} is watching it. This can take a few minutes.</p>
                : <>
                    <Clip label="Your try" id={a.id} at={null} />
                    {a.differences.length === 0 && <p>Nothing important looked different.</p>}
                    {a.differences.map((d, i) => (
                      <div key={i} className="difference">
                        <strong>{d.title}</strong>
                        <p>{recipe.teacher}: {d.theirs}</p><p>You: {d.yours}</p>
                        {d.asked ? <p className="soft">{family.agent_name} is asking {recipe.teacher}. The answer will come in your chat.</p>
                          : n === 0 && recipe.asks_left > 0 && <button className="quiet" onClick={() => void act(
                              () => api.POST("/api/attempts/{recording_id}/ask", { params: { path: { recording_id: a.id } }, body: { difference: i } }), () => void load(),
                            )}>Ask {recipe.teacher} if this matters</button>}
                      </div>
                    ))}
                  </>}
            </div>
          ))}
        </section>
      )}

      </div>
      </div>
      {!old && <Sharing recipe={recipe} family={family} onChange={load} />}
      <details>
        <summary>How this recipe came together</summary>
        <ul className="history">{recipe.versions.map((v) => <li key={v.id}><button className="quiet" onClick={() => void showVersion(v.id)}>{day(v.created_at)}</button> {v.reason}</li>)}</ul>
      </details>
      {recipe.mine && !old && (
        <div className="row">
          <button className="primary" onClick={() => turn(() => setEditing(true))}>{recipe.check.length ? "Check or correct it" : "Correct it"}</button>
          <button className="quiet danger" onClick={() => {
            if (confirm(`Delete ${recipe.guide.title} for the whole family?\n\nThis removes its videos, history and messages. It can't be undone.`))
              void act(() => api.DELETE("/api/recipes/{recipe_id}", { params: { path: { recipe_id: id } } }), () => { location.hash = "recipes"; });
          }}>Delete</button>
        </div>
      )}
    </article>
  );
}
