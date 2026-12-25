import { api, type Recipe, type RecipeCard } from "./api";

// What was last seen, so moving between pages is instant. Pages still fetch again to stay up to date.
// It lives only in memory and is gone when the page closes or someone signs out.
export const seen: { list: RecipeCard[] | null; recipes: Map<string, Recipe> } = { list: null, recipes: new Map() };

export async function fetchRecipe(id: string) {
  const reply = await api.GET("/api/recipes/{recipe_id}", { params: { path: { recipe_id: id } } });
  if (reply.data) seen.recipes.set(id, reply.data); else seen.recipes.delete(id);
  return reply;
}
