import { useMutation, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, errorMessage, fieldErrors, type CraftRequest, type RecipeIndex } from "@/api/client";
import { unwrap, useCharacters, useGameData, useInvalidate } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { ClassDot, ClassName } from "@/components/game";
import { Button, Card, Field, Input, PageTitle, Select, Spinner } from "@/components/ui";
import { WowheadLink } from "@/components/wowhead";
import { findClass, formatDateTime } from "@/lib/game";
import { isOfficerOrAbove } from "@/lib/roles";
import { useWowheadTooltips } from "@/lib/wowhead";
import { requiredComponents } from "@/lib/craft";

type Scope = "open" | "mine" | "doable" | "all";
const SCOPES: { value: Scope; label: string }[] = [
  { value: "open", label: "Ouvertes" },
  { value: "doable", label: "Je peux les faire" },
  { value: "mine", label: "Mes demandes" },
  { value: "all", label: "Toutes" },
];
const STATUS_LABEL: Record<CraftRequest["status"], string> = {
  open: "Ouverte",
  taken: "Prise en charge",
  delivered: "Livrée",
  cancelled: "Annulée",
};
const MATERIALS_LABEL = {
  none: "Aucun composant fourni",
  partial: "Composants partiels",
  all: "Tous les composants fournis",
};

function useDebounced(value: string, delay = 250) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(id);
  }, [value, delay]);
  return debounced;
}

export function CraftsPage() {
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const q = useDebounced(query.trim());
  const [scope, setScope] = useState<Scope>(params.has("demande") ? "all" : "open");
  const recipeId = Number(params.get("recette") ?? 0);
  const [creating, setCreating] = useState(recipeId > 0);
  const picked = useQuery({
    queryKey: ["recipes", "by-id", recipeId],
    queryFn: () => unwrap(api.GET("/api/recipes/", { params: { query: { recipe: recipeId } } })),
    enabled: recipeId > 0,
  });
  function closeForm() {
    setCreating(false);
    if (recipeId) setParams({}, { replace: true });
  }
  const gamedata = useGameData();
  const highlighted = Number(params.get("demande") ?? 0);

  const crafters = useQuery({
    queryKey: ["recipes", "crafters", q],
    queryFn: () => unwrap(api.GET("/api/recipes/", { params: { query: { q, known: true } } })),
    enabled: q.length >= 2,
    placeholderData: (previous) => previous,
  });
  const requests = useQuery({
    queryKey: ["craft-requests", scope],
    refetchInterval: 30000,
    queryFn: () => unwrap(api.GET("/api/craft-requests/", { params: { query: { scope } } })),
  });
  useWowheadTooltips([crafters.data, requests.data]);

  return (
    <>
      <PageTitle
        actions={
          <Button
            variant={creating ? "ghost" : "primary"}
            onClick={() => (creating ? closeForm() : setCreating(true))}
          >
            {creating ? "Annuler" : "Nouvelle demande"}
          </Button>
        }
      >
        Crafts
      </PageTitle>

      {creating &&
        (recipeId > 0 && picked.isPending ? (
          <Spinner />
        ) : (
          <RequestForm
            key={recipeId}
            initial={picked.data?.[0] ?? null}
            onDone={() => {
              closeForm();
              setScope("mine");
            }}
          />
        ))}

      <section className="mb-6">
        <h2 className="mb-2 text-sm text-muted">Qui sait crafter ?</h2>
        <Card className="space-y-3">
          <Input
            value={query}
            placeholder="Nom de recette ou d'objet (FR ou EN)…"
            onChange={(e) => setQuery(e.target.value)}
          />
          {q.length < 2 ? (
            <p className="text-xs text-muted">
              Tape au moins deux lettres. Seules les recettes connues par au moins un perso de la guilde
              apparaissent.
            </p>
          ) : crafters.isPending ? (
            <Spinner />
          ) : crafters.data?.length === 0 ? (
            <p className="text-sm text-muted">Personne ne connaît de recette correspondant à « {q} ».</p>
          ) : (
            <ul className="divide-y divide-border/60 text-sm">
              {crafters.data?.map((recipe) => (
                <li key={recipe.id} className="flex flex-wrap items-center gap-3 py-2">
                  <img src={recipe.icon_url} alt="" className="size-8 rounded border border-border" />
                  <div className="min-w-0 flex-1">
                    <WowheadLink
                      kind="spell"
                      id={recipe.id}
                      className="font-medium text-text hover:text-gold"
                    >
                      {recipe.name}
                    </WowheadLink>
                    <div className="text-xs text-muted">
                      {gamedata.data?.professions.find((p) => p.slug === recipe.profession)?.name}{" "}
                      {recipe.min_skill}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs">
                    <Button
                      onClick={() => {
                        setParams({ recette: String(recipe.id) });
                        setCreating(true);
                        window.scrollTo({ top: 0 });
                      }}
                    >
                      Demander
                    </Button>
                    {recipe.crafters.map((c) => (
                      <Link
                        key={c.character_id}
                        to={`/personnages/${c.character_id}`}
                        className="flex items-center gap-1 rounded border border-border px-2 py-1 text-text hover:border-gold"
                      >
                        <ClassDot playerClass={findClass(gamedata.data, c.player_class)} />
                        <ClassName playerClass={findClass(gamedata.data, c.player_class)}>{c.name}</ClassName>
                        <span className="text-muted">
                          {c.owner_name} · {c.skill}
                        </span>
                      </Link>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>

      <section>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h2 className="text-sm text-muted">Demandes</h2>
          <div className="ml-auto flex flex-wrap gap-1.5">
            {SCOPES.map((s) => (
              <button
                key={s.value}
                type="button"
                onClick={() => setScope(s.value)}
                className="option"
                aria-pressed={scope === s.value}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
        {requests.isPending ? (
          <Spinner />
        ) : requests.data?.length === 0 ? (
          <Card className="text-sm text-muted">Aucune demande ici.</Card>
        ) : (
          <div className="space-y-2">
            {requests.data
              ?.slice()
              .sort((a, b) => Number(b.id === highlighted) - Number(a.id === highlighted))
              .map((craft) => (
                <RequestCard key={craft.id} craft={craft} highlighted={craft.id === highlighted} />
              ))}
          </div>
        )}
      </section>
    </>
  );
}

function RequestCard({ craft, highlighted }: { craft: CraftRequest; highlighted: boolean }) {
  const me = useCurrentUser();
  const invalidate = useInvalidate();
  const characters = useCharacters();
  const gamedata = useGameData();
  const [error, setError] = useState<string | null>(null);
  const mine = (characters.data ?? []).filter((c) => c.owner.id === me.id);
  const eligible = mine.filter(
    (c) =>
      (!craft.target_character || craft.target_character.id === c.id || isOfficerOrAbove(me.site_role)) &&
      craft.recipe.crafters.some((k) => k.character_id === c.id),
  );
  // Les personnages arrivent après le premier rendu : on retombe sur le premier éligible
  // tant que l'utilisateur n'a pas choisi explicitement.
  const [chosenId, setCharacterId] = useState<number | null>(null);
  const characterId =
    eligible.find((c) => c.id === (chosenId ?? craft.target_character?.id))?.id ?? eligible[0]?.id ?? null;
  const isRequester = craft.requester.id === me.id;
  const isCrafter = craft.crafter?.owner.id === me.id;
  const officer = isOfficerOrAbove(me.site_role);

  const act = useMutation({
    mutationFn: async (kind: "take" | "deliver" | "release" | "cancel") => {
      const base = { params: { path: { id: craft.id } } };
      let error: unknown;
      if (kind === "take") {
        if (characterId === null) throw { detail: "Aucun de tes personnages ne connaît cette recette." };
        ({ error } = await api.POST("/api/craft-requests/{id}/take/", {
          ...base,
          body: { character: characterId },
        }));
      } else if (kind === "deliver") {
        ({ error } = await api.POST("/api/craft-requests/{id}/deliver/", base));
      } else if (kind === "release") {
        ({ error } = await api.POST("/api/craft-requests/{id}/release/", base));
      } else {
        ({ error } = await api.POST("/api/craft-requests/{id}/cancel/", base));
      }
      if (error) throw error;
    },
    onSuccess: () => {
      setError(null);
      return invalidate(["craft-requests"]);
    },
    onError: (e) => setError(errorMessage(e)),
  });

  const canTake =
    craft.status === "open" &&
    eligible.length > 0 &&
    !isRequester &&
    (!craft.target_character || eligible.some((c) => c.id === craft.target_character?.id) || officer);

  return (
    <Card
      className={clsx(
        "grid grid-cols-[auto_minmax(0,1fr)] items-start gap-3 text-sm md:grid-cols-[auto_minmax(0,1fr)_auto]",
        highlighted && "border-gold/60",
        !["open", "taken"].includes(craft.status) && "opacity-60",
      )}
    >
      <img src={craft.recipe.icon_url} alt="" className="size-9 rounded border border-border" />
      <div className="min-w-0 flex-1">
        <div className="font-medium leading-6">
          {craft.quantity} ×{" "}
          <WowheadLink kind="spell" id={craft.recipe.id} className="text-text hover:text-gold">
            {craft.recipe.name}
          </WowheadLink>
          <span className="ml-2 inline-block rounded-sm border border-gold/50 px-1.5 py-0.5 text-xs text-gold">
            {gamedata.data?.professions.find((p) => p.slug === craft.recipe.profession)?.name ??
              craft.recipe.profession}{" "}
            {craft.recipe.min_skill}
          </span>
          <span
            className={clsx(
              "ml-2 rounded border px-1.5 py-0.5 text-xs",
              craft.status === "open"
                ? "border-gold/50 text-gold"
                : craft.status === "taken"
                  ? "border-alliance/50 text-alliance"
                  : "border-border text-muted",
            )}
          >
            {STATUS_LABEL[craft.status]}
          </span>
        </div>
        <div className="text-xs text-muted">
          Pour <Link to={`/membres/${craft.requester.id}`}>{craft.requester.display_name}</Link> ·{" "}
          {craft.recipient && (
            <>
              <Link to={`/personnages/${craft.recipient.id}`}>{craft.recipient.name}</Link> ·{" "}
            </>
          )}
          {formatDateTime(craft.created_at)} · {MATERIALS_LABEL[craft.materials ?? "none"]}
          {craft.target_character && (
            <>
              {" "}
              · cible{" "}
              <ClassName playerClass={findClass(gamedata.data, craft.target_character.player_class)}>
                {craft.target_character.name}
              </ClassName>
            </>
          )}
          {craft.crafter && (
            <>
              {" "}
              · par{" "}
              <ClassName playerClass={findClass(gamedata.data, craft.crafter.player_class)}>
                {craft.crafter.name}
              </ClassName>{" "}
              ({craft.crafter.owner.display_name})
            </>
          )}
          {craft.note && <span className="mt-1 block break-words text-text">« {craft.note} »</span>}
        </div>
        {craft.components?.length > 0 && (
          <details className="mt-2">
            <summary className="cursor-pointer text-xs text-gold">
              Composants ·{" "}
              {craft.components.some((c) => c.remaining === null)
                ? "détail non précisé"
                : craft.components.every((c) => !c.remaining)
                  ? "tout est fourni"
                  : craft.components.filter((c) => c.remaining).length + " à compléter"}
            </summary>
            <div className="mt-2 grid max-w-lg grid-cols-[minmax(0,1fr)_auto_auto_auto] gap-x-2 gap-y-1 text-xs tabular-nums sm:gap-x-3">
              <span>Objet</span>
              <span>Requis</span>
              <span>Promis</span>
              <span>Reste</span>
              {craft.components.map((c) => (
                <div key={c.item_id} className="contents">
                  <WowheadLink kind="item" id={c.item_id} className="break-words">
                    {c.name}
                  </WowheadLink>
                  <span>{c.count}</span>
                  <span>{c.supplied ?? "?"}</span>
                  <span className={c.remaining ? "text-gold" : "text-muted"}>{c.remaining ?? "?"}</span>
                </div>
              ))}
            </div>
          </details>
        )}
        {error && <p className="text-xs text-danger">{error}</p>}
      </div>
      <div className="col-start-2 flex flex-wrap items-center gap-2 empty:hidden md:col-start-3">
        {canTake && (
          <>
            {eligible.length > 1 && (
              <Select value={characterId ?? ""} onChange={(e) => setCharacterId(Number(e.target.value))}>
                {eligible.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            )}
            <Button disabled={act.isPending} onClick={() => act.mutate("take")}>
              Je m'en occupe
            </Button>
          </>
        )}
        {craft.status === "taken" && (isCrafter || isRequester || officer) && (
          <Button disabled={act.isPending} onClick={() => act.mutate("deliver")}>
            Livrée
          </Button>
        )}
        {craft.status === "taken" && (isCrafter || officer) && (
          <Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate("release")}>
            Rendre
          </Button>
        )}
        {["open", "taken"].includes(craft.status) && (isRequester || officer) && (
          <Button variant="danger" disabled={act.isPending} onClick={() => act.mutate("cancel")}>
            Annuler
          </Button>
        )}
      </div>
    </Card>
  );
}

function RequestForm({ initial, onDone }: { initial: RecipeIndex | null; onDone: () => void }) {
  const invalidate = useInvalidate();
  const [query, setQuery] = useState("");
  const q = useDebounced(query.trim());
  const [recipe, setRecipe] = useState<RecipeIndex | null>(initial);
  const me = useCurrentUser();
  const chars = useCharacters();
  const mine = (chars.data ?? []).filter((c) => c.owner.id === me.id);
  const [recipient, setRecipient] = useState("");
  const [offers, setOffers] = useState<Record<string, number>>({});
  const [quantity, setQuantity] = useState(1);
  const [materials, setMaterials] = useState<"none" | "partial" | "all">("none");
  const parts = requiredComponents(recipe, quantity);
  const supplied = Object.fromEntries(
    parts.map((p) => [p.item_id, materials === "all" ? p.count : Math.min(p.count, offers[p.item_id] ?? 0)]),
  );
  const valid =
    Number.isInteger(quantity) &&
    quantity >= 1 &&
    quantity <= 200 &&
    Object.values(supplied).every((n) => Number.isInteger(n) && n >= 0);
  useWowheadTooltips([recipe]);
  const [target, setTarget] = useState<number | "">("");
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const gamedata = useGameData();

  const results = useQuery({
    queryKey: ["recipes", "search", q],
    queryFn: () => unwrap(api.GET("/api/recipes/", { params: { query: { q } } })),
    enabled: q.length >= 2 && !recipe,
  });

  const create = useMutation({
    mutationFn: async () => {
      if (!recipe) throw { detail: "Choisis une recette." };
      const { error } = await api.POST("/api/craft-requests/", {
        body: {
          recipe_id: recipe.id,
          recipient_id: recipient ? Number(recipient) : null,
          ...(parts.length ? { supplied } : {}),
          quantity,
          materials,
          note,
          target_character_id: target === "" ? null : target,
        },
      });
      if (error) throw error;
    },
    onSuccess: async () => {
      await invalidate(["craft-requests"]);
      onDone();
    },
    onError: (e) => setErrors(fieldErrors(e)),
  });

  return (
    <Card className="mb-6 space-y-3">
      <h3 className="font-display text-lg">Nouvelle demande de craft</h3>
      {recipe ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <img src={recipe.icon_url} alt="" className="size-8 rounded border border-border" />
          <span className="font-medium">{recipe.name}</span>
          <span className="min-w-0 text-muted">
            {gamedata.data?.professions.find((p) => p.slug === recipe.profession)?.name} {recipe.min_skill} ·{" "}
            {recipe.crafters.length} crafteur{recipe.crafters.length > 1 && "s"} dans la guilde
          </span>
          <Button
            variant="ghost"
            onClick={() => {
              setRecipe(null);
              setTarget("");
              setQuantity(1);
              setMaterials("none");
              setOffers({});
              setErrors({});
            }}
          >
            Changer
          </Button>
        </div>
      ) : (
        <Field label="Recette (nom de recette ou d'objet)">
          <Input value={query} autoFocus onChange={(e) => setQuery(e.target.value)} />
          {results.data && results.data.length > 0 && (
            <ul className="mt-1 max-h-60 divide-y divide-border/60 overflow-y-auto rounded-md border border-border bg-bg text-sm">
              {results.data.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => setRecipe(r)}
                    className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-surface-2"
                  >
                    <img src={r.icon_url} alt="" className="size-6 rounded" loading="lazy" />
                    <span className="flex-1 truncate">{r.name}</span>
                    <span className="text-xs text-muted">
                      {r.crafters.length ? `${r.crafters.length} crafteur(s)` : "personne ne la connaît"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Field>
      )}
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Quantité">
          <Input
            type="number"
            min={1}
            max={200}
            value={quantity}
            onChange={(e) => setQuantity(Number(e.target.value))}
          />
        </Field>
        <Field label="Personnage destinataire">
          <Select className="w-full" value={recipient} onChange={(e) => setRecipient(e.target.value)}>
            <option value="">Mon compte</option>
            {mine.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} {c.surname}
              </option>
            ))}
          </Select>
        </Field>
        {recipe && !parts.length && (
          <Field label="Composants">
            <Select
              className="w-full"
              value={materials}
              onChange={(e) => setMaterials(e.target.value as typeof materials)}
            >
              {(Object.keys(MATERIALS_LABEL) as (keyof typeof MATERIALS_LABEL)[]).map((k) => (
                <option key={k} value={k}>
                  {MATERIALS_LABEL[k]}
                </option>
              ))}
            </Select>
          </Field>
        )}
        <Field label="Crafteur ciblé (facultatif)">
          <Select
            className="w-full"
            value={target}
            disabled={!recipe}
            onChange={(e) => setTarget(e.target.value === "" ? "" : Number(e.target.value))}
          >
            <option value="">Ouvert à tous</option>
            {recipe?.crafters
              .filter((c) => c.owner_id !== me.id)
              .map((c) => (
                <option key={c.character_id} value={c.character_id}>
                  {c.name} ({c.owner_name}, {c.skill})
                </option>
              ))}
          </Select>
        </Field>
      </div>
      {parts.length > 0 && (
        <div className="space-y-3 rounded-md border border-border bg-bg p-3">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="mr-auto text-sm text-gold">
              Composants
              {(recipe?.quantity ?? 1) > 1 &&
                " · " + Math.ceil(quantity / (recipe?.quantity ?? 1)) + " fabrication(s)"}
            </h4>
            <Button variant="ghost" onClick={() => setMaterials("all")}>
              Tout fournir
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setMaterials("none");
                setOffers({});
              }}
            >
              Ne rien fournir
            </Button>
          </div>
          <div className="grid grid-cols-[minmax(0,1fr)_auto_4rem_auto] items-center gap-x-2 gap-y-2 text-xs tabular-nums sm:gap-x-5 sm:text-sm">
            <span>Objet</span>
            <span>Requis</span>
            <span>Je fournis</span>
            <span>Reste</span>
            {parts.map((p) => (
              <div className="contents" key={p.item_id}>
                <WowheadLink kind="item" id={p.item_id} className="break-words">
                  {p.name}
                </WowheadLink>
                <span>{p.count}</span>
                <Input
                  type="number"
                  min={0}
                  max={p.count}
                  value={supplied[p.item_id]}
                  aria-label={"Quantité fournie · " + p.name}
                  onChange={(e) => {
                    setMaterials("partial");
                    setOffers({ ...supplied, [p.item_id]: Number(e.target.value) });
                  }}
                />
                <span className={supplied[p.item_id] === p.count ? "text-muted" : "text-gold"}>
                  {p.count - supplied[p.item_id]}
                </span>
              </div>
            ))}
          </div>
          <div className="text-xs text-muted">
            Le reste est à fournir par l’artisan. Seul l’addon peut lire tes sacs.
          </div>
        </div>
      )}
      <Field
        label={recipe?.profession === "enchanting" ? "Lieu et disponibilités" : "Note (pourboire, urgence…)"}
      >
        <Input value={note} maxLength={240} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="flex items-center gap-3">
        <Button disabled={!recipe || !valid || create.isPending} onClick={() => create.mutate()}>
          Envoyer la demande
        </Button>
        {Object.values(errors).map((error, i) => (
          <span key={i} className="text-sm text-danger">
            {error}
          </span>
        ))}
      </div>
    </Card>
  );
}
