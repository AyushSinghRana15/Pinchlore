"use client";
import { type FormEvent, useState } from "react";
import { api, type Guide, OFFLINE, problem, type Recipe } from "@/lib/api";

const lines = (text: string) => text.split("\n").map((x) => x.trim()).filter(Boolean);

export function GuideEditor({ recipe, onDone }: { recipe: Recipe; onDone: (saved: boolean) => void }) {
  const [guide, setGuide] = useState<Guide>(recipe.guide);
  const [lists, setLists] = useState({ tools: recipe.guide.tools.join("\n"), tips: recipe.guide.tips.join("\n"), not_known: recipe.guide.not_known.join("\n") });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const change = (part: Partial<Guide>) => setGuide((g) => ({ ...g, ...part }));
  const swap = <T,>(all: T[], at: number, part: Partial<T>) => all.map((x, i) => (i === at ? { ...x, ...part } : x));

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    const cleaned: Guide = {
      ...guide, tools: lines(lists.tools), tips: lines(lists.tips), not_known: lines(lists.not_known),
      ingredients: guide.ingredients.filter((x) => x.name.trim()).map((x) => ({ ...x, amount: x.amount?.trim() || null })),
      steps: guide.steps.filter((x) => x.text.trim()).map((x) => ({ ...x, done_when: x.done_when?.trim() || null })),
    };
    try {
      const { error } = await api.PUT("/api/recipes/{recipe_id}", { params: { path: { recipe_id: recipe.id } }, body: { base: recipe.version, guide: cleaned } });
      if (!error) return onDone(true);
      setError(problem(error));
    } catch { setError(OFFLINE); }
    setBusy(false);
  }

  return (
    <form className="scroll fields" onSubmit={save}>
      <h1>Correct the recipe</h1>
      <label>Name<input required maxLength={200} value={guide.title} onChange={(e) => change({ title: e.target.value })} /></label>
      <label>In a sentence<textarea rows={2} value={guide.summary} onChange={(e) => change({ summary: e.target.value })} /></label>
      <fieldset>
        <legend>Ingredients</legend>
        {guide.ingredients.map((x, i) => (
          <div key={i} className="pair">
            <input aria-label={`Ingredient ${i + 1}`} value={x.name} onChange={(e) => change({ ingredients: swap(guide.ingredients, i, { name: e.target.value }) })} />
            <input aria-label={`Amount of ingredient ${i + 1}`} placeholder="Amount" value={x.amount ?? ""} onChange={(e) => change({ ingredients: swap(guide.ingredients, i, { amount: e.target.value }) })} />
          </div>
        ))}
        <button type="button" className="quiet" onClick={() => change({ ingredients: [...guide.ingredients, { name: "", amount: null }] })}>Add an ingredient</button>
      </fieldset>
      <fieldset>
        <legend>Steps</legend>
        {guide.steps.map((x, i) => (
          <div key={i} className="step">
            <textarea rows={3} aria-label={`Step ${i + 1}`} value={x.text} onChange={(e) => change({ steps: swap(guide.steps, i, { text: e.target.value }) })} />
            <input aria-label={`Step ${i + 1} is ready when`} placeholder="Ready when…" value={x.done_when ?? ""} onChange={(e) => change({ steps: swap(guide.steps, i, { done_when: e.target.value }) })} />
          </div>
        ))}
        <button type="button" className="quiet" onClick={() => change({ steps: [...guide.steps, { text: "", done_when: null, video_seconds: null }] })}>Add a step</button>
      </fieldset>
      {([["tools", "Tools"], ["tips", "Tips"], ["not_known", "Still a mystery"]] as const).map(([key, name]) => (
        <label key={key}>{name}, one on each line<textarea rows={3} value={lists[key]} onChange={(e) => setLists({ ...lists, [key]: e.target.value })} /></label>
      ))}
      <p className="soft">Clear a line to remove it. Saving confirms every amount.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="primary" disabled={busy}>Save</button><button type="button" className="quiet" onClick={() => onDone(false)}>Cancel</button></div>
    </form>
  );
}
