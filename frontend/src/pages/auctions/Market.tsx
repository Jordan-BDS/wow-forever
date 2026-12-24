import { Fragment } from "react";
import {
  useSetFavoriteItem,
  type AuctionCategory,
  type AuctionFilters,
  type AuctionOverview,
  type AuctionRow,
  type AuctionSort,
} from "@/api/auctions";
import { errorMessage } from "@/api/client";
import { Icon } from "@/components/Icon";
import { formatDateTime } from "@/lib/game";
import type { Navigation } from "../AuctionsPage";
import { Delta, Empty, Favorite, Money, Paging, Picture, Search } from "./MarketUI";
import { crossed, sorts } from "./marketHelpers";
import { ItemDetail } from "./ItemDetail";

const qualities = [
  "Médiocre",
  "Commun",
  "Inhabituel",
  "Rare",
  "Épique",
  "Légendaire",
  "Artefact",
  "Héritage",
];
function categories(tree: AuctionCategory[], prefix = ""): React.ReactNode {
  return tree.map((c) => (
    <Fragment key={c.key}>
      <option value={c.key}>
        {prefix}
        {c.label}
      </option>
      {categories(c.children, prefix + c.label + " › ")}
    </Fragment>
  ));
}
export function Market({
  nav,
  data,
  filters,
  pending,
}: {
  nav: Navigation;
  data: AuctionOverview;
  filters: AuctionFilters;
  pending: boolean;
}) {
  const favorite = useSetFavoriteItem();
  const { sort, order, category, quality, since, favorites } = filters;
  const moving = sort === "sold" || sort === "posted";
  const variable = moving || sort === "up" || sort === "down";
  const selection = nav.selected || (!nav.mobile ? data.results[0]?.item_id : 0);
  const picked = data.results.find((r) => r.item_id === selection);
  function toggle(row: AuctionRow) {
    if (
      row.favorite &&
      (row.buy_price || row.sell_price) &&
      !window.confirm("Retirer " + row.name + " des favoris et supprimer ses alertes Discord ?")
    )
      return;
    favorite.mutate({ itemId: row.item_id, favorite: !row.favorite });
  }
  function changeSort(name: AuctionSort, desc: boolean) {
    nav.filter({ tri: name, sens: desc ? "desc" : null });
  }
  function header(key: AuctionSort, label: string, opposite?: AuctionSort) {
    const ascending = sort === key && (!!opposite || order === "asc");
    const descending = opposite ? sort === opposite : sort === key && order === "desc";
    return (
      <button
        className="hv-sort"
        aria-pressed={ascending || descending}
        aria-label={"Trier par " + label}
        onClick={() =>
          opposite ? changeSort(ascending ? opposite : key, false) : changeSort(key, ascending)
        }
      >
        {label}
        {ascending ? " ↑" : descending ? " ↓" : ""}
      </button>
    );
  }
  const narrowed = !!(category || quality != null || nav.query || variable);
  const empty =
    !data.baseline && variable
      ? "Pas de scan de référence pour cette période."
      : favorites && !data.favorites
        ? "Clique sur une étoile dans Marché pour suivre un objet."
        : moving
          ? "Aucun mouvement estimable entre ces deux scans."
          : "Aucun objet ne correspond aux filtres.";
  return (
    <>
      <div className="hv-tools">
        <Search
          value={nav.query}
          onChange={(q) => nav.filter({ q })}
          placeholder="Objet en français, anglais ou ID"
        />
        <select
          aria-label="Catégorie"
          value={category}
          onChange={(e) => nav.filter({ type: e.target.value })}
        >
          <option value="">Toutes catégories</option>
          {categories(data.categories)}
        </select>
        <select
          aria-label="Rareté"
          value={quality ?? ""}
          onChange={(e) => nav.filter({ rarete: e.target.value })}
        >
          <option value="">Toutes raretés</option>
          {qualities.map((label, i) => (
            <option key={i} value={i}>
              {label}
            </option>
          ))}
        </select>
        <select
          aria-label="Classement"
          value={variable ? sort : sort + "." + order}
          onChange={(e) => {
            const [k, dir] = e.target.value.split(".");
            changeSort(k as AuctionSort, dir === "desc");
          }}
        >
          <option value="name.asc">Nom de A à Z</option>
          <option value="name.desc">Nom de Z à A</option>
          <option value="price.asc">Prix croissant</option>
          <option value="price.desc">Prix décroissant</option>
          <option value="listed.desc">Plus d’enchères</option>
          <option value="listed.asc">Moins d’enchères</option>
          {(["up", "down", "sold", "posted"] as const).map((k) => (
            <option key={k} value={k}>
              {sorts[k]}
            </option>
          ))}
        </select>
      </div>
      {favorite.isError && (
        <p role="alert" className="hv-error">
          {errorMessage(favorite.error)}
        </p>
      )}
      <div className="hv-split">
        <div className="hv-listbox">
          {moving && (
            <p className="hv-context">
              Écart net estimé entre les scans, classé par valeur. Une offre disparue a pu être vendue,
              retirée ou expirer. La valeur suppose une unité par enchère.
            </p>
          )}
          {favorites && (
            <p className="hv-context">
              Tes favoris et leurs seuils Discord. Sélectionne un objet pour voir tes achats et reventes.
            </p>
          )}
          <div className="hv-panel" aria-busy={pending}>
            <div className="hv-row hv-labels">
              <span />
              {header("name", "Objet")}
              <span className="hv-qty">{header("listed", "Offres")}</span>
              {header("price", "Prix min.")}
              {moving ? <span>Offres ±</span> : header("up", "Var.", "down")}
            </div>
            {data.results.map((row) => {
              const active = selection === row.item_id;
              const alert = crossed(row);
              const count = row.gone
                ? "Hors vente"
                : row.listed == null
                  ? "Offres inconnues"
                  : row.listed + " enchère" + (row.listed > 1 ? "s" : "");
              return (
                <div key={row.item_id} className="hv-row" data-picked={active}>
                  <Favorite
                    active={row.favorite}
                    name={row.name}
                    onToggle={() => toggle(row)}
                    busy={favorite.isPending || pending}
                  />
                  <button className="hv-pick" aria-pressed={active} onClick={() => nav.pick(row.item_id)}>
                    <Picture url={row.icon_url} quality={row.quality} />
                    <span>
                      {row.name}
                      <small className="hv-mobile-qty">{count}</small>
                      {alert && (
                        <small className="hv-hit">
                          <Icon name="bell" size={12} />
                          {alert} atteint
                        </small>
                      )}
                      {favorites && (row.buy_price || row.sell_price) ? (
                        <small className="hv-limits">
                          {row.buy_price != null && (
                            <span>
                              Achat ≤ <Money copper={row.buy_price} />
                            </span>
                          )}
                          {row.sell_price != null && (
                            <span>
                              Vente ≥ <Money copper={row.sell_price} />
                            </span>
                          )}
                        </small>
                      ) : null}
                    </span>
                  </button>
                  <span className="hv-qty">
                    {moving && row.previous_listed != null ? row.previous_listed + " → " : ""}
                    {row.listed ?? "?"}
                  </span>
                  <span>
                    {row.gone ? <span className="hv-note">Hors vente</span> : <Money copper={row.price} />}
                  </span>
                  <span className="hv-delta">
                    {moving && row.listed_change != null ? (
                      <>
                        <span className={row.listed_change < 0 ? "text-danger" : "text-success"}>
                          {row.listed_change > 0 ? "+" : ""}
                          {row.listed_change}
                        </span>
                        <small>
                          ≈ <Money copper={row.moved} />
                        </small>
                      </>
                    ) : (
                      <Delta row={row} />
                    )}
                  </span>
                </div>
              );
            })}
            {!data.results.length && (
              <Empty>
                {empty}
                {narrowed && (
                  <button
                    className="hv-action"
                    onClick={() => nav.filter({ q: null, type: null, rarete: null, tri: null, sens: null })}
                  >
                    Réinitialiser les filtres
                  </button>
                )}
              </Empty>
            )}
          </div>
          <Paging {...data} onPage={nav.page} unit="objet" />
          <p className="hv-note">
            {data.baseline
              ? "Comparaison avec le scan du " + formatDateTime(data.baseline.scanned_at)
              : since === "prev"
                ? "Aucun scan précédent."
                : "Pas encore de scan assez ancien pour cette comparaison."}
          </p>
        </div>
        {!!selection && (
          <ItemDetail
            key={data.house + ":" + selection}
            itemId={selection}
            row={picked}
            data={data}
            onFavorite={toggle}
            busy={favorite.isPending || pending}
            onBack={() => nav.pick(null)}
          />
        )}
      </div>
    </>
  );
}
