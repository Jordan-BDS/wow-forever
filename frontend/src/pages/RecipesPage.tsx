import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api, type RecipeIndex } from "@/api/client";
import { unwrap, useGameData } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { Button, Card, Input, PageTitle, Select, Spinner, Pill, Field } from "@/components/ui";
import { WowheadLink } from "@/components/wowhead";
import { useWowheadTooltips } from "@/lib/wowhead";
import { DetailButton } from "@/components/DetailButton";
import { useCompact } from "@/lib/useCompact";
import { useDebounced } from "@/lib/useDebounced";
import { requiredComponents } from "@/lib/craft";
const filters = [
  ["", "Toutes"],
  ["known", "Connues"],
  ["missing", "Manquantes"],
  ["unknown", "À vérifier"],
] as const;
export function RecipesPage() {
  const game = useGameData(),
    me = useCurrentUser(),
    compact = useCompact();
  const [params, set] = useSearchParams();
  const query = params.get("q") ?? "",
    q = useDebounced(query.trim()),
    profession = params.get("metier") ?? "";
  const coverage = filters.find(([v]) => v === params.get("couverture"))?.[0] ?? "";
  const artisan = Number(params.get("artisan")) || undefined;
  function update(k: string, v: string) {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v);
    else p.delete(k);
    if (k !== "selection") p.delete("selection");
    if (k === "metier" || k === "couverture") p.delete("artisan");
    set(p, { replace: true, preventScrollReset: true });
  }
  const enabled = q.length >= 2 || !!profession || !!coverage || !!artisan;
  const recipes = useInfiniteQuery({
    queryKey: ["recipes", "catalogue", q, profession, coverage, artisan],
    initialPageParam: 0,
    queryFn: ({ pageParam, signal }) =>
      unwrap(
        api.GET("/api/recipes/", {
          signal,
          params: {
            query: {
              q,
              profession: profession || undefined,
              artisan,
              known: coverage === "known" || undefined,
              coverage: coverage === "missing" || coverage === "unknown" ? coverage : undefined,
              offset: pageParam,
            },
          },
        }),
      ),
    getNextPageParam: (last: RecipeIndex[], _, offset) =>
      last.length === 300 ? offset + last.length : undefined,
    enabled,
  });
  const rows = recipes.data?.pages.flat() ?? [];
  const active = rows.find((r) => r.id === Number(params.get("selection"))) ?? rows[0];
  useWowheadTooltips([recipes.data, active?.id]);
  const job = (r: RecipeIndex) =>
    game.data?.professions.find((p) => p.slug === r.profession)?.name ?? r.profession;
  const craft = (target?: number) => {
    const p = new URLSearchParams(params);
    p.set("selection", String(active.id));
    return (
      <Link
        className={target && target !== artisan ? "text-gold" : "action action-primary"}
        state={{ catalogue: p.toString() }}
        to={`/crafts?recette=${active.id}${target ? "&artisan=" + target : ""}`}
      >
        {target && target !== artisan ? "Choisir" : "Demander ce craft →"}
      </Link>
    );
  };
  const details = active && (
    <div className="review-detail space-y-4">
      <Card className="space-y-3 bg-gradient-to-br from-surface-2 to-surface">
        <div className="eyebrow">
          {job(active)} · {active.min_skill}
        </div>
        <h2>
          <WowheadLink kind="spell" id={active.id}>
            {active.name}
          </WowheadLink>
        </h2>
        {active.product && (
          <p>
            {active.quantity} × {active.product.name}
          </p>
        )}
        {active.source && <small className="text-muted">{active.source}</small>}
        {requiredComponents(active, 1).map((p) => (
          <div key={p.item_id} className="between text-sm">
            <WowheadLink kind="item" id={p.item_id}>
              {p.name}
            </WowheadLink>
            <b>× {p.count}</b>
          </div>
        ))}
        {active.crafters.length ? (
          craft(
            active.crafters.some((c) => c.character_id === artisan && c.owner_id !== me.id)
              ? artisan
              : undefined,
          )
        ) : (
          <p className="notice">
            {coverage === "missing"
              ? "Aucun artisan ne connaît cette recette d’après les relevés."
              : "Aucun artisan recensé pour cette recette."}{" "}
            <Link to="/profil">Vérifier la synchronisation</Link>
          </p>
        )}
      </Card>
      {!!active.crafters.length && (
        <section className="collection">
          <h2 className="review-line">Qui sait le faire ?</h2>
          {active.crafters.map((c) => (
            <div key={c.character_id} className="review-line">
              <Link to={"/personnages/" + c.character_id}>
                {c.name} · {c.skill}
              </Link>
              {c.owner_id !== me.id &&
                (artisan === c.character_id ? <small>Artisan choisi</small> : craft(c.character_id))}
            </div>
          ))}
        </section>
      )}
    </div>
  );
  return (
    <>
      <PageTitle
        actions={
          <button className="text-gold" onClick={() => set({}, { replace: true })}>
            Effacer les filtres
          </button>
        }
      >
        Recettes
      </PageTitle>
      <Card className="space-y-3 mb-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Nom français ou anglais">
            <Input
              type="search"
              value={query}
              placeholder="Ex. Barre, Boots…"
              onChange={(e) => update("q", e.target.value)}
            />
          </Field>
          <Field label="Métier">
            <Select value={profession} onChange={(e) => update("metier", e.target.value)}>
              <option value="">Tous les métiers</option>
              {game.data?.professions.map((p) => (
                <option key={p.slug} value={p.slug}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <div className="between">
          <div className="choices">
            {filters.map(([key, label]) => (
              <Pill key={key} active={key === coverage} onClick={() => update("couverture", key)}>
                {label}
              </Pill>
            ))}
          </div>
          {artisan && (
            <button className="text-gold" onClick={() => update("artisan", "")}>
              {active?.crafters.find((c) => c.character_id === artisan)?.name ?? "Artisan"} ×
            </button>
          )}
        </div>
        {coverage === "unknown" && <p>Un relevé manque ou date de plus de 14 jours.</p>}
      </Card>
      {!enabled ? (
        <p className="text-muted">
          Tape deux lettres, choisis un métier ou filtre les recettes par couverture.
        </p>
      ) : recipes.isError ? (
        <Card role="alert">
          Catalogue indisponible. <button onClick={() => void recipes.refetch()}>Réessayer</button>
        </Card>
      ) : recipes.isPending || query.trim() !== q ? (
        <Spinner />
      ) : !active ? (
        <Card>Aucune recette pour ces critères.</Card>
      ) : (
        <div className="review-split">
          <section className="collection">
            <h2 className="review-line bg-surface-2">
              Catalogue · {rows.length}
              {recipes.hasNextPage ? "+" : ""}
            </h2>
            {rows.map((r) => (
              <div key={r.id}>
                <DetailButton active={active.id === r.id} onClick={() => update("selection", String(r.id))}>
                  <img src={r.icon_url} alt="" className="size-9 rounded-md" loading="lazy" />
                  <span className="flex-1 font-medium">
                    {r.name}
                    <small className="block text-muted">
                      {job(r)} · {r.min_skill}
                    </small>
                  </span>
                  <small className={r.crafters.length ? "text-success" : "text-gold"}>
                    {r.crafters.length
                      ? r.crafters.length + " artisan" + (r.crafters.length > 1 ? "s" : "")
                      : coverage === "missing"
                        ? "Manquante"
                        : "À vérifier"}
                  </small>
                </DetailButton>
                {r === active && compact && <div className="md:hidden p-2 bg-bg">{details}</div>}
              </div>
            ))}
            {recipes.hasNextPage && (
              <Button
                className="m-3"
                disabled={recipes.isFetchingNextPage}
                onClick={() => void recipes.fetchNextPage()}
              >
                Voir plus de recettes
              </Button>
            )}
          </section>
          {!compact && details}
        </div>
      )}
    </>
  );
}
