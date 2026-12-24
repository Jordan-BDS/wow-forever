import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { AuctionsPage } from "../AuctionsPage";

const { get, put } = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn() }));
vi.mock("@/auth/useCurrentUser", () => ({ useCurrentUser: () => ({ site_role: "member" }) }));
vi.mock("@/api/client", () => ({ api: { GET: get, PUT: put }, errorMessage: () => "Erreur" }));
vi.mock(import("@/lib/wowhead"), async (original) => ({
  ...(await original()),
  useWowheadTooltips: () => {},
}));

const item = {
  item_id: 12363,
  name: "Cristal des arcanes",
  quality: 4,
  icon_url: "",
  listed: 2,
  price: 172304,
  favorite: true,
  buy_price: 180000,
  sell_price: null,
};
const base = {
  house: "PvP",
  houses: [],
  scan: { id: 1, scanned_at: "2026-11-19T10:00:00Z", items: 1 },
  page: 1,
  pages: 1,
  total: 1,
  favorites: 1,
};
const recipe = {
  name: "Barre d’arcanite",
  recipe_id: 111,
  profession: "Alchimie",
  icon_url: "",
  quantity: 1,
  product: null,
  cost: 500,
  missing: 1,
  profit: null,
  margin: null,
  reagents: [{ ...item, count: 1, price: null, total: null }],
};

function show(query = "") {
  get.mockImplementation(async (path: string) => {
    if (path === "/api/sync/auctions/recipes/") return { data: { ...base, followed: 1, results: [recipe] } };
    if (path === "/api/recipes/")
      return { data: [{ crafters: [{ name: "Thrall", character_id: 1, skill: 300 }] }] };
    if (path.includes("/items/")) return { data: { ...item, points: [], trades: [], round_trips: [] } };
    return { data: { ...base, categories: [], since: "day", results: [item] } };
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/hv" + query]}>
        <AuctionsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => vi.clearAllMocks());

it("keeps market filters when moving between the three tabs", async () => {
  show("?rarete=0&q=cristal");
  const rarity = await screen.findByRole("combobox", { name: "Rareté" });
  expect(rarity).toHaveValue("0");
  fireEvent.click(screen.getByRole("button", { name: /Mon suivi/ }));
  expect(await screen.findByRole("searchbox")).toHaveValue("");
  await waitFor(() =>
    expect(get).toHaveBeenCalledWith(
      "/api/sync/auctions/",
      expect.objectContaining({ params: { query: expect.objectContaining({ favorites: true }) } }),
    ),
  );
  fireEvent.click(screen.getByRole("button", { name: "Coûts de craft" }));
  expect(await screen.findByText("Prix incomplet · sous-total connu")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Marché" }));
  expect(await screen.findByRole("searchbox")).toHaveValue("cristal");
  expect(screen.getByRole("combobox", { name: "Rareté" })).toHaveValue("0");
});

it("saves the exact Discord threshold in copper, including a blank sale threshold", async () => {
  put.mockResolvedValue({ data: {} });
  show();
  expect(await screen.findByText(/Seuil d’achat atteint/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Modifier" }));
  const [, silver, copper] = screen.getAllByRole("spinbutton");
  fireEvent.change(silver, { target: { value: "23" } });
  fireEvent.change(copper, { target: { value: "4" } });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(put).toHaveBeenCalledWith("/api/sync/auctions/favorites/{item_id}/alerts/", {
      params: { path: { item_id: 12363 } },
      body: { buy_price: 182304, sell_price: null },
    }),
  );
});

it("links an incomplete recipe to the guild and opens the missing ingredient without reporting a price", async () => {
  show("?vue=crafts");
  const detail = within(await screen.findByRole("complementary", { name: "Détail de la recette" }));
  expect(detail.getByText("Incomplet")).toBeVisible();
  expect(detail.queryByText(/% du coût/)).not.toBeInTheDocument();
  expect(await detail.findByRole("link", { name: /Thrall/ })).toHaveAttribute("href", "/personnages/1");
  expect(detail.getByRole("link", { name: "Demander ce craft" })).toHaveAttribute(
    "href",
    "/crafts?recette=111&hv=PvP",
  );
  fireEvent.click(detail.getByRole("button", { name: /Cristal des arcanes/ }));
  expect(await screen.findByRole("searchbox")).toHaveValue("12363");
  fireEvent.click(await screen.findByRole("button", { name: "Retour à la recette" }));
  expect(await screen.findByText("Prix incomplet · sous-total connu")).toBeVisible();
});
