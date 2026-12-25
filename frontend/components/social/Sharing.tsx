"use client";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, type Family, OFFLINE, problem, type Recipe, recording } from "@/lib/api";
import { IN_APP } from "@/lib/social";

/** Family or Social: the teacher decides who can see a recipe, and it starts as Family. */
export function Sharing({ recipe, family, onChange }: { recipe: Recipe; family: Family; onChange: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const { shared } = recipe, organiser = family.members.find((m) => m.id === family.me)?.organiser;

  async function stop() {
    if (!confirm("Take this recipe off Social?\n\nIts ratings and comments are deleted, and it leaves the shelves of families who saved it. Your family keeps the recipe.")) return;
    setError("");
    try {
      const { error } = await api.DELETE("/api/social/share/{recipe_id}", { params: { path: { recipe_id: recipe.id } } });
      if (error) setError(problem(error)); else await onChange();
    } catch { setError(OFFLINE); }
  }
  if (!recipe.mine) return shared && (
    <section><h2>Who can see it</h2><p>Everyone. {recipe.teacher} shared it. <a className="quiet" href={IN_APP.dish(shared.post_id)}>See the public page</a></p>
      {error && <p className="error" role="alert">{error}</p>}
      {organiser && <button className="quiet danger" onClick={() => void stop()}>Take it off Social</button>}</section>
  );
  return (
    <section className="sharing">
      <h2>Who can see it</h2>
      <div className="choice" role="group" aria-label="Who can see it">
        <button aria-pressed={!shared} onClick={() => { if (shared) void stop(); }}><strong>Family</strong><span>Only the {family.name} family</span></button>
        <button aria-pressed={!!shared} onClick={() => { if (!shared) setOpen(true); }}><strong>Social</strong><span>Everyone can cook and rate it</span></button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {shared?.hidden && <p className="note">People reported this, so it&apos;s hidden from everyone until it has been checked.</p>}
      {shared && !shared.hidden && <div className="row"><a className="quiet" href={IN_APP.dish(shared.post_id)}>See the public page</a><button className="quiet" onClick={() => setOpen(true)}>{shared.outdated ? "Update the public copy" : "Change what's shared"}</button></div>}
      {shared?.outdated && <p className="soft">Your family&apos;s recipe has changed since you shared it. The public copy stays as it was until you update it.</p>}
      {open && <ShareDialog recipe={recipe} family={family} onClose={async (changed) => { setOpen(false); if (changed) await onChange(); }} />}
    </section>
  );
}

function ShareDialog({ recipe, family, onClose }: { recipe: Recipe; family: Family; onClose: (changed: boolean) => void }) {
  const box = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState<string | null>(null);
  const [picture, setPicture] = useState(recipe.shared ? recipe.shared.picture : false);
  const [video, setVideo] = useState(recipe.shared ? recipe.shared.video : false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    box.current?.showModal();
    api.GET("/api/social/me").then(({ data }) => data?.name ?? "", () => "").then((known) => setName((typed) => typed ?? known)); // never over what's been typed
  }, []);
  const g = recipe.guide;
  const lists: [string, string[]][] = [
    ["Ingredients", g.ingredients.map((x) => (x.amount ? `${x.name}: ${x.amount}` : x.name))], ["Tools", g.tools],
    ["Steps", g.steps.map((s) => (s.done_when ? `${s.text} Ready when: ${s.done_when}` : s.text))], ["Tips", g.tips], ["Still a mystery", g.not_known],
  ];
  async function share(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      const { error } = await api.POST("/api/social/share", { body: { recipe_id: recipe.id, name: name ?? "", picture, video } });
      if (!error) return onClose(true);
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }
  return (
    <dialog ref={box} onCancel={() => onClose(false)} aria-labelledby="share">
      <form className="fields" onSubmit={share}>
        <h2 id="share">Share {recipe.guide.title} with everyone</h2>
        <p>Anyone on the internet will be able to read what&apos;s in this box. Check it for names or anything private. To change something, choose Not now, then Correct it.</p>
        <div className="exactly" tabIndex={0} role="region" aria-label="Exactly what will be shared">
          <strong>{g.title}</strong><p>{g.summary}</p>
          {lists.map(([name, lines]) => lines.length > 0 && <div key={name}><strong>{name}</strong><ul>{lines.map((x, i) => <li key={i}>{x}</li>)}</ul></div>)}
        </div>
        <p className="soft">Your family&apos;s name and your chats stay private. Something you told Pip is only shared if it became part of the recipe above, such as a tip.</p>
        <label>Your public name<input name="name" required maxLength={40} value={name ?? ""} placeholder={family.members.find((m) => m.id === family.me)?.name} onChange={(e) => setName(e.target.value)} /></label>
        {recipe.lesson && <>
          <img src={recording(recipe.lesson, "poster")} alt="The picture that would be shared" />
          <label className="tick"><input type="checkbox" checked={picture} onChange={(e) => setPicture(e.target.checked)} />Share this picture</label>
          <label className="tick"><input type="checkbox" checked={video} onChange={(e) => setVideo(e.target.checked)} />Share the whole video, with its sound</label>
          {video && <p className="soft">Everyone who can be seen or heard in it should have agreed.</p>}
        </>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row"><button className="primary" disabled={busy}>{recipe.shared ? "Update" : "Share with everyone"}</button><button type="button" className="quiet" onClick={() => onClose(false)}>Not now</button></div>
      </form>
    </dialog>
  );
}
