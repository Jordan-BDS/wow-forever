import { QueryClient } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { prefetchPage } from "./prefetch";

it("ne précharge que les résumés de l'accueil", () => {
  const client = new QueryClient();
  const prefetch = vi.spyOn(client, "prefetchQuery").mockResolvedValue(undefined);
  prefetchPage(client, "/");
  expect(prefetch.mock.calls.map(([query]) => query.queryKey)).toEqual([
    ["events", "upcoming"],
    ["polls", "active"],
    ["sync", "highlights"],
  ]);
  prefetch.mockClear();
  prefetchPage(client, "/recettes");
  expect(prefetch.mock.calls.map(([query]) => query.queryKey)).toEqual([["gamedata"]]);
});
