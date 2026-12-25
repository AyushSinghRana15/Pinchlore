"use client";
import { useEffect, useState } from "react";
import { api, OFFLINE, problem, recording, type RecipeCard } from "@/lib/api";
import { seen } from "@/lib/recipes";

export function Library({ news }: { news?: number }) {
  const [search, setSearch] = useState("");
  const [recipes, setRecipes] = useState<RecipeCard[] | null>(seen.list);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      api.GET("/api/recipes", { params: { query: { search } } }).then(
        ({ data, error }) => { if (current) { setError(error ? problem(error) : ""); if (data) { setRecipes(data); if (!search) seen.list = data; } } },
        () => { if (current) setError(OFFLINE); });
    }, search ? 250 : 0);
    return () => { current = false; clearTimeout(timer); };
  }, [search, news]);

  return (
    <div className="scroll library">
      <input type="search" className="search" aria-label="Search recipes" placeholder="Search a dish, person or ingredient" value={search} onChange={(e) => setSearch(e.target.value)} />
      {error && <p className="error" role="alert">{error}</p>}
      {!recipes && !error && <p className="soft">Opening…</p>}
      {recipes?.length === 0 && <p>{search ? "Nothing matches that." : "No recipes yet. Ask for a dish in the chat, and say who makes it."}</p>}
      <ul className="recipes">
        {recipes?.map((r) => (
          <li key={r.id}>
            <a href={`#recipe/${r.id}`}>
              {r.poster ? <img src={recording(r.poster, "poster")} alt="" loading="lazy" style={{ viewTransitionName: `dish-${r.id}` }} /> : <span className="no-video">Told in words</span>}
              <strong>{r.title}</strong>
              <span className="soft">{r.mine ? "Taught by you" : `Taught by ${r.teacher}`}{r.mine && r.to_check > 0 && `, ${r.to_check} to check`}</span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
