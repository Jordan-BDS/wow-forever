import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api } from "@/api/client";
import { useCharacters, useGameData, unwrap } from "@/api/hooks";
import { Portrait } from "@/components/Portrait";
import { ClassName } from "@/components/game";
import { Card, PageTitle, Select, PageSkeleton, Field } from "@/components/ui";
import { findClass } from "@/lib/game";
export function ProfessionsPage() {
  const characters = useCharacters(),
    game = useGameData();
  const counts = useQuery({
    queryKey: ["recipes", "coverage"],
    queryFn: () => unwrap(api.GET("/api/recipes/coverage/")),
  });
  const [params, setParams] = useSearchParams();
  if (characters.isPending || game.isPending) return <PageSkeleton />;
  if (characters.isError || game.isError) return <Card role="alert">Impossible de charger les métiers.</Card>;
  const jobs = game.data.professions;
  const all = characters.data.flatMap((c) => (c.professions ?? []).map((p) => ({ c, p })));
  const selected =
    jobs.find((j) => j.slug === params.get("metier")) ??
    jobs.find((j) => all.some(({ p }) => p.profession === j.slug)) ??
    jobs[0];
  if (!selected) return <Card>Aucun métier disponible.</Card>;
  const rows = all
    .filter(({ p }) => p.profession === selected.slug)
    .sort((a, b) => (b.p.skill ?? 0) - (a.p.skill ?? 0));
  const status = counts.data?.find((a) => a.profession === selected.slug);
  const catalogue = "/recettes?metier=" + encodeURIComponent(selected.slug);
  return (
    <>
      <PageTitle actions={<Link to="/recettes">Tout le catalogue →</Link>}>Métiers de la guilde</PageTitle>
      <div className="grid gap-4 items-start md:grid-cols-[minmax(16rem,1fr)_1.5fr]">
        <Card className="space-y-4 bg-gradient-to-br from-surface-2 to-surface">
          <Field label="Métier">
            <Select
              value={selected.slug}
              onChange={(e) => setParams({ metier: e.target.value }, { replace: true })}
            >
              {jobs.map((j) => (
                <option key={j.slug} value={j.slug}>
                  {j.name} · {all.filter(({ p }) => p.profession === j.slug).length}
                </option>
              ))}
            </Select>
          </Field>
          <div className="eyebrow">Couverture de la guilde</div>
          {status ? (
            <>
              <h2 className="sheet-title">
                {status.known} / {status.total} recettes connues
              </h2>
              <progress
                className="w-full accent-success"
                max={status.total}
                value={status.known}
                aria-label="Recettes connues"
              />
              <div className="choices">
                <Link className="action action-ghost" to={catalogue + "&couverture=known"}>
                  Connues · {status.known}
                </Link>
                <Link
                  className="action action-ghost"
                  to={catalogue + "&couverture=" + (status.complete ? "missing" : "unknown")}
                >
                  {status.complete ? "Manquantes" : "À vérifier"} · {status.total - status.known}
                </Link>
              </div>
              {!status.complete && (
                <p className="text-muted text-sm">
                  Relevés absents ou anciens. Ouvre le métier dans le jeu puis fais /reload.
                </p>
              )}
            </>
          ) : (
            <p>
              {counts.isPending
                ? "Calcul de la couverture…"
                : counts.isError
                  ? "Couverture indisponible."
                  : "Pas de recettes au catalogue pour ce métier."}
            </p>
          )}
          {status && (
            <Link className="action action-primary" to={catalogue}>
              Parcourir les recettes
            </Link>
          )}
          {selected.slug === "enchanting" && (
            <p className="notice">
              Pour un enchantement, indique tes disponibilités et le lieu du rendez-vous dans la demande.
            </p>
          )}
          {!!status?.preview?.length && (
            <section className="mt-4">
              <h2 className="sheet-title mb-2">Recettes connues</h2>
              {status.preview.map((r) => (
                <Link
                  className="review-line"
                  key={r.id}
                  to={catalogue + "&couverture=known&selection=" + r.id}
                >
                  <span>
                    {r.name}
                    <small className="block text-muted">
                      {r.artisans} artisan{r.artisans > 1 && "s"}
                    </small>
                  </span>
                  →
                </Link>
              ))}
            </section>
          )}
        </Card>
        <section className="collection">
          <h2 className="review-line sheet-title">
            {selected.name} · {rows.length} artisan{rows.length !== 1 && "s"}
          </h2>
          {!rows.length && <p className="p-4">Aucun artisan recensé dans les derniers envois.</p>}
          {rows.map(({ c, p }) => (
            <div className="review-line" key={c.id}>
              <Portrait slug={c.player_class} className="size-10" />
              <div className="flex-1">
                <Link to={"/personnages/" + c.id}>
                  <ClassName playerClass={findClass(game.data, c.player_class)}>{c.name}</ClassName>
                </Link>
                <Link className="block text-xs text-muted" to={"/membres/" + c.owner.id}>
                  {c.owner.display_name}{" "}
                  {selected.specializations.find((x) => x.slug === p.specialization)?.name}
                </Link>
              </div>
              <div className="text-right">
                <strong className="text-gold">{p.skill ?? "—"}</strong>
                {status?.by_character && (
                  <small className="block text-muted">
                    {status.by_character[c.id] ?? 0} recette{status.by_character[c.id] !== 1 && "s"}
                  </small>
                )}
              </div>
              {status && (
                <Link className="option" to={catalogue + "&artisan=" + c.id}>
                  Recettes
                </Link>
              )}
            </div>
          ))}
        </section>
      </div>
    </>
  );
}
