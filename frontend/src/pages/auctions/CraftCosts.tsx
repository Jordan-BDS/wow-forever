import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { useSetFavoriteRecipe, type AuctionRecipe, type RecipeCosts } from "@/api/auctions";
import { api, errorMessage } from "@/api/client";
import { unwrap } from "@/api/hooks";
import { WowheadLink } from "@/components/wowhead";
import { useWowheadTooltips } from "@/lib/wowhead";
import type { Navigation } from "../AuctionsPage";
import { Back, Empty, Favorite, Money, Paging, Picture, Search } from "./MarketUI";

type OpenItem = (id: number) => void;
function Difference({ recipe: r }: { recipe: AuctionRecipe }) {
  if (r.missing || r.profit == null) return <span className="hv-note">{r.missing ? "Incomplet" : "—"}</span>;
  return (
    <span className={r.profit === 0 ? "text-muted" : r.profit > 0 ? "text-success" : "text-danger"}>
      <Money signed copper={r.profit} />
    </span>
  );
}
export function CraftCosts({
  nav,
  data,
  favorites,
  pending,
  openItem,
}: {
  nav: Navigation;
  data: RecipeCosts;
  favorites: boolean;
  pending: boolean;
  openItem: OpenItem;
}) {
  const favorite = useSetFavoriteRecipe();
  const picked =
    data.results.find((r) => r.recipe_id === nav.selected) ??
    (!nav.mobile && !pending ? data.results[0] : undefined);
  const toggle = (r: AuctionRecipe) => (
    <Favorite
      name={r.name}
      active={r.favorite}
      busy={favorite.isPending || pending}
      onToggle={() => favorite.mutate(r)}
    />
  );
  return (
    <>
      <div className="hv-tools hv-recipe-tools">
        <Search
          value={nav.query}
          onChange={(q) => nav.filter({ q })}
          placeholder="Recette, produit ou métier"
        />
        <div className="hv-switch" role="group" aria-label="Recettes affichées">
          <button aria-pressed={!favorites} onClick={() => nav.filter({ favoris: null })}>
            Toutes
          </button>
          <button aria-pressed={favorites} onClick={() => nav.filter({ favoris: 1 })}>
            Mes recettes favorites ({data.favorites})
          </button>
        </div>
      </div>
      {favorite.isError && (
        <p className="hv-error" role="alert">
          {errorMessage(favorite.error)}
        </p>
      )}
      <div className="hv-split">
        <div className="hv-listbox">
          {nav.query.trim().length === 1 && (
            <p className="hv-context">Saisis au moins deux caractères pour filtrer les recettes.</p>
          )}
          <div className="hv-panel" aria-busy={pending}>
            <div className="hv-row hv-recipe hv-labels">
              <span />
              <span>Recette</span>
              <span>Coût</span>
              <span className="hv-qty">Produit</span>
              <span>Écart</span>
            </div>
            {data.results.map((r) => (
              <div className="hv-row hv-recipe" key={r.recipe_id} data-picked={picked === r}>
                {toggle(r)}
                <button className="hv-pick" aria-pressed={picked === r} onClick={() => nav.pick(r.recipe_id)}>
                  <Picture url={r.icon_url} quality={r.product?.quality} />
                  <span>
                    {r.name}
                    <small className="hv-note">{r.profession}</small>
                  </span>
                </button>
                <Money copper={r.missing ? null : r.cost} />
                <span className="hv-qty">
                  <Money copper={r.revenue} />
                </span>
                <Difference recipe={r} />
              </div>
            ))}
            {!data.results.length && (
              <Empty>
                {favorites && !data.favorites
                  ? "Ajoute une recette aux favoris avec son étoile."
                  : "Aucune recette trouvée."}
                {(favorites || nav.query) && (
                  <button className="hv-action" onClick={() => nav.filter({ q: null, favoris: null })}>
                    Afficher toutes les recettes
                  </button>
                )}
              </Empty>
            )}
          </div>
          <Paging {...data} onPage={nav.page} unit="recette" />
        </div>
        {picked ? (
          <aside className="hv-panel hv-detail" aria-label="Détail de la recette">
            <Back onClick={() => nav.pick(null)} />
            <RecipeDetail house={data.house} recipe={picked} openItem={openItem} star={toggle(picked)} />
          </aside>
        ) : (
          nav.full &&
          !pending && (
            <div className="hv-panel hv-empty">
              <Back onClick={() => nav.pick(null)} />
              Cette recette n’est plus dans la liste.
            </div>
          )
        )}
      </div>
    </>
  );
}

function RecipeDetail({
  recipe: r,
  house,
  openItem,
  star,
}: {
  recipe: AuctionRecipe;
  house: string;
  openItem: OpenItem;
  star: React.ReactNode;
}) {
  const recipe = r.recipe_id;
  const product = r.product;
  const guild = useQuery({
    queryKey: ["recipes", "by-id", recipe],
    queryFn: ({ signal }) => unwrap(api.GET("/api/recipes/", { params: { query: { recipe } }, signal })),
    staleTime: 60000,
  });
  const crafters = guild.data?.[0]?.crafters ?? [];
  useWowheadTooltips([recipe]);
  return (
    <>
      <div className="hv-head">
        <Picture url={r.icon_url} quality={r.product?.quality} />
        <div>
          <h2>
            <WowheadLink kind="spell" id={recipe}>
              {r.name}
            </WowheadLink>
          </h2>
          <div className="hv-note">
            {r.profession} {r.min_skill || ""} · 1 fabrication{r.quantity > 1 ? " × " + r.quantity : ""}
          </div>
        </div>
        {star}
      </div>
      <div className="hv-hero">
        <div>
          {r.missing ? "Prix incomplet · sous-total connu" : "Coût des composants"}
          <strong>
            <Money copper={r.cost} />
          </strong>
        </div>
        <div>
          Prix du produit{r.quantity > 1 ? " × " + r.quantity : ""}
          <b>
            <Money copper={r.revenue} />
          </b>
        </div>
      </div>
      <div className="hv-reagents">
        <div>
          <span>Composants</span>
          <span>Total</span>
        </div>
        {r.reagents.map((c) => (
          <button key={c.item_id} onClick={() => openItem(c.item_id)}>
            <Picture url={c.icon_url} quality={c.quality} />
            <span>
              {c.count} × <span>{c.name} ↗</span>
              {c.count > 1 && c.price != null && (
                <small className="hv-note">
                  <Money copper={c.price} /> l’unité
                </small>
              )}
            </span>
            {c.total == null ? <span className="hv-note">Sans prix</span> : <Money copper={c.total} />}
          </button>
        ))}
        {product && (
          <button onClick={() => openItem(product.item_id)}>
            <Picture url={product.icon_url} quality={product.quality} />
            <span>
              Produit · <span>{product.name} ↗</span>
            </span>
            <Money copper={r.revenue} />
          </button>
        )}
      </div>
      <div className="hv-balance">
        <b>Écart brut estimé</b>
        <div>
          <Difference recipe={r} />
          {!r.missing && r.margin != null && (
            <small className="hv-note">
              {r.margin.toLocaleString("fr-FR", { signDisplay: "exceptZero" })} % du coût
            </small>
          )}
        </div>
      </div>
      <p className="hv-note">
        {r.missing > 0
          ? r.missing +
            " composant" +
            (r.missing > 1
              ? "s sans prix. Le sous-total exclut ces composants."
              : " sans prix. Le sous-total exclut ce composant.")
          : !r.reagents.length
            ? "Composants inconnus."
            : !r.product
              ? "Cette recette n’a pas de produit vendable à l’HV."
              : r.revenue == null
                ? "Aucun prix de vente au dernier scan."
                : "Avant commission, aux prix minimums du dernier scan."}
      </p>
      <section className="hv-guild">
        <h3>Artisans de la guilde</h3>
        {guild.isError ? (
          <p className="hv-note">Artisans indisponibles.</p>
        ) : guild.isPending ? (
          <p className="hv-note">Recherche des artisans…</p>
        ) : !crafters.length ? (
          <p className="hv-note">Aucun artisan connu pour cette recette.</p>
        ) : (
          <div>
            {crafters.map((c) => (
              <Link key={c.character_id} to={"/personnages/" + c.character_id}>
                {c.name} <span>{c.skill}</span>
              </Link>
            ))}
          </div>
        )}
        {crafters.length > 0 && (
          <Link
            className="hv-action"
            to={"/crafts?recette=" + recipe + (house ? "&hv=" + encodeURIComponent(house) : "")}
          >
            Demander ce craft
          </Link>
        )}
      </section>
    </>
  );
}
