import type { RecipeIndex } from "@/api/client";
export function estimateBalance(
  parts: Ingredient[],
  supplied: Record<string, number>,
  prices: { item_id: number; price: number | null }[],
) {
  let copper = 0;
  for (const part of parts) {
    const remaining = part.count - (supplied[part.item_id] ?? 0);
    if (remaining <= 0) continue;
    const price = prices.find((p) => p.item_id === part.item_id)?.price;
    if (price == null) return null;
    copper += price * remaining;
  }
  return copper;
}

type Ingredient = { item_id: number; name: string; count: number };

export function requiredComponents(
  recipe: Pick<RecipeIndex, "quantity" | "reagents"> | null,
  quantity: number,
): Ingredient[] {
  if (!recipe || !Array.isArray(recipe.reagents)) return [];
  const casts = Math.ceil(Math.max(1, quantity) / Math.max(1, recipe.quantity ?? 1));
  const rows = new Map<number, Ingredient>();
  for (const row of recipe.reagents) {
    if (!Number.isInteger(row?.item_id) || row.item_id <= 0 || !Number.isInteger(row.count) || row.count <= 0)
      continue;
    const previous = rows.get(row.item_id)?.count ?? 0;
    rows.set(row.item_id, {
      item_id: row.item_id,
      name: row.name || "Objet " + row.item_id,
      count: previous + casts * row.count,
    });
  }
  return Array.from(rows.values());
}
