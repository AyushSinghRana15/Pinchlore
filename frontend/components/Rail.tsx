"use client";
import { useEffect, useState } from "react";
import { api, type Family, recording } from "@/lib/api";
import { seen } from "@/lib/recipes";

/** Beside the chat on wide screens: the newest recipes and who is here. */
export function Rail({ family, news }: { family: Family; news?: number }) {
  const [recipes, setRecipes] = useState(seen.list ?? []);
  useEffect(() => {
    api.GET("/api/recipes", { params: { query: { search: "" } } }).then(({ data }) => { if (data) { seen.list = data; setRecipes(data); } }, () => {});
  }, [news]);
  return (
    <aside className="rail">
      <h2>Newest recipes</h2>
      {recipes.length === 0 && <p className="soft">They&apos;ll appear here once someone has taught one.</p>}
      <ul>
        {recipes.slice(0, 4).map((r) => (
          <li key={r.id}><a href={`#recipe/${r.id}`}>
            {r.poster ? <img src={recording(r.poster, "poster")} alt="" /> : <span className="no-video" aria-hidden="true" />}
            <span><strong>{r.title}</strong><span className="soft">{r.mine ? "Taught by you" : `Taught by ${r.teacher}`}</span></span>
          </a></li>
        ))}
      </ul>
      <h2>In this family</h2>
      <ul>{family.members.map((m) => <li key={m.id} className="person"><b aria-hidden="true">{[...m.name][0]}</b><span>{m.name}<span className="soft">{m.relation || (m.joined ? "" : "Not joined yet")}</span></span></li>)}</ul>
    </aside>
  );
}
