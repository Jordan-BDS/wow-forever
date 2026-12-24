import { useEffect, useState, useSyncExternalStore } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";
import {
  DEFAULT_AUCTION_FILTERS,
  useAuctions,
  useRecipeCosts,
  type AuctionOverview,
  type AuctionSince,
  type AuctionSort,
} from "@/api/auctions";
import { PageTitle, PageSkeleton } from "@/components/ui";
import { formatDateTime } from "@/lib/game";
import { useDebounced } from "@/lib/useDebounced";
import { Market } from "./auctions/Market";
import { sorts } from "./auctions/marketHelpers";
import { CraftCosts } from "./auctions/CraftCosts";
import "./auctions/auctions.css";

const tabs = { marche: "Marché", suivi: "Mon suivi", crafts: "Coûts de craft" };
type Tab = keyof typeof tabs;
const periods: [AuctionSince, string][] = [
  ["prev", "Scan préc."],
  ["day", "24 h"],
  ["week", "7 jours"],
];
const media = "(max-width: 799px)";
function watch(change: () => void) {
  const m = window.matchMedia?.(media);
  m?.addEventListener("change", change);
  return () => m?.removeEventListener("change", change);
}
type Patch = Record<string, string | number | null>;
export type Navigation = {
  query: string;
  selected: number;
  mobile: boolean;
  full: boolean;
  filter: (patch: Patch) => void;
  page: (page: number) => void;
  pick: (id: number | null) => void;
};

export function AuctionsPage() {
  const [params] = useSearchParams();
  const tab = params.get("vue");
  const view = tab === "suivi" || tab === "crafts" ? tab : "marche";
  return <Board key={view} tab={view} />;
}

function Board({ tab }: { tab: Tab }) {
  const [params, set] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const mobile = useSyncExternalStore(watch, () => window.matchMedia?.(media).matches ?? false);
  const prefix = tab === "marche" ? "" : tab + "-";
  const read = (key: string) => params.get(prefix + key) ?? "";
  const patch = (changes: Patch, replace = false, reset = false, origin?: "list" | "recipe") => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v == null || v === "") p.delete(k);
      else p.set(k, String(v));
    }
    set(p, {
      replace,
      preventScrollReset: !reset,
      state: origin ? { origin } : replace ? location.state : null,
    });
  };
  const update = (changes: Patch, replace = true, reset = false) =>
    patch(Object.fromEntries(Object.entries(changes).map(([k, v]) => [prefix + k, v])), replace, reset);
  const craft = tab === "crafts";
  const query = read("q");
  const q = useDebounced(query.trim());
  const house = params.get("hv") ?? "";
  const since = periods.find(([id]) => id === params.get("depuis"))?.[0] ?? DEFAULT_AUCTION_FILTERS.since;
  const selected =
    Number(read("id")) > 0 && Number.isSafeInteger(Number(read("id"))) ? Number(read("id")) : 0;
  const page = Math.max(1, Number.parseInt(read("page")) || 1);
  const sort = Object.hasOwn(sorts, read("tri")) ? (read("tri") as AuctionSort) : "name";
  const order = read("sens") === "desc" ? "desc" : "asc";
  const quality = /^[0-7]$/.test(read("rarete")) ? Number(read("rarete")) : undefined;
  const filters = {
    house,
    sort,
    order,
    since,
    q,
    page,
    quality,
    category: read("type"),
    favorites: tab === "suivi",
  } as const;
  const favoriteRecipes = read("favoris") === "1";
  const market = useAuctions(filters, !craft);
  const recipes = useRecipeCosts({ house, q, page, scope: favoriteRecipes ? "favorites" : "all" }, craft);
  const active = craft ? recipes : market;
  const data = active.data;
  const pending = active.isPlaceholderData || q !== query.trim();
  const full = mobile && !!selected;
  const nav: Navigation = {
    query,
    selected,
    mobile,
    full,
    filter: (changes) => update({ page: null, ...(craft ? { id: null } : {}), ...changes }),
    page: (p) => update({ page: p, ...(craft ? { id: null } : {}) }, false, true),
    pick: (id) => {
      if (
        id === null &&
        (location.state?.origin === "recipe" || (mobile && location.state?.origin === "list"))
      )
        void navigate(-1);
      else {
        const opening = mobile && id != null;
        patch({ [prefix + "id"]: id }, !opening, opening, opening ? "list" : undefined);
      }
    },
  };
  const changeTab = (key: Tab) => patch({ vue: key === "marche" ? null : key }, false, true);
  const openItem = (id: number) =>
    patch(
      { vue: null, id, q: String(id), page: null, rarete: null, type: null, tri: null, sens: null },
      false,
      true,
      "recipe",
    );
  const total = craft ? recipes.data?.followed : market.data?.favorites;
  return (
    <div className="hv" data-detail={full}>
      <PageTitle
        showTabs={false}
        actions={
          data && (
            <ScanInfo
              data={data}
              onHouse={(value) =>
                patch({
                  hv: value,
                  page: null,
                  "suivi-page": null,
                  "crafts-page": null,
                  id: null,
                  "suivi-id": null,
                  "crafts-id": null,
                })
              }
            />
          )
        }
      >
        Hôtel des ventes
      </PageTitle>
      <div className="hv-nav">
        <nav aria-label="Hôtel des ventes">
          {(Object.keys(tabs) as Tab[]).map((k) => (
            <button
              key={k}
              aria-pressed={k === tab}
              onClick={() => (k === tab ? nav.pick(null) : changeTab(k))}
            >
              {tabs[k]}
              {k === "suivi" && !!total && <span>{total}</span>}
            </button>
          ))}
        </nav>
        {!craft && (
          <div className="hv-compare">
            <span>Comparer sur</span>
            <div role="group" aria-label="Période de comparaison">
              {periods.map(([key, label]) => (
                <button
                  key={key}
                  aria-pressed={key === since}
                  onClick={() => patch({ depuis: key, page: null, "suivi-page": null }, true)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
      {active.isError && (
        <div className="hv-error" role="alert">
          Échec du chargement des {craft ? "coûts" : "prix"}.{" "}
          <button className="hv-action" onClick={() => void active.refetch()}>
            Réessayer
          </button>
        </div>
      )}
      {!data && !active.isError && <PageSkeleton />}
      {data && !data.scan && (
        <div className="hv-panel hv-empty">
          <strong>Aucun scan reçu pour cet hôtel.</strong>
          <p>
            En jeu, lance « Scan Prices » dans NaowhForever ou un scan complet dans Auctionator, puis fais
            /reload ou déconnecte-toi. Le compagnon transmet le relevé.
          </p>
        </div>
      )}
      {craft
        ? recipes.data && (
            <CraftCosts
              nav={nav}
              data={recipes.data}
              favorites={favoriteRecipes}
              pending={pending}
              openItem={openItem}
            />
          )
        : market.data?.scan && <Market nav={nav} data={market.data} filters={filters} pending={pending} />}
    </div>
  );
}

function ScanInfo({
  data,
  onHouse,
}: {
  data: Pick<AuctionOverview, "house" | "scan" | "houses">;
  onHouse: (house: string) => void;
}) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(id);
  }, []);
  if (!data.scan) return null;
  const { scanned_at: at, items } = data.scan;
  const age = Math.max(0, Math.floor((now - Date.parse(at)) / 60000));
  const relative =
    age < 1
      ? "à l’instant"
      : age < 60
        ? "il y a " + age + " min"
        : age < 1440
          ? "il y a " + Math.floor(age / 60) + " h"
          : "du " + formatDateTime(at);
  return (
    <div className="hv-scan">
      {data.houses.length > 1 ? (
        <select aria-label="Hôtel" value={data.house} onChange={(e) => onHouse(e.target.value)}>
          {data.houses.map((h) => (
            <option key={h.house}>{h.house}</option>
          ))}
        </select>
      ) : (
        <b>{data.house}</b>
      )}
      <time className={age >= 360 ? "old" : ""} dateTime={at} title={formatDateTime(at)}>
        Scan {relative}
      </time>
      <span>{items.toLocaleString("fr-FR")} objets</span>
    </div>
  );
}
