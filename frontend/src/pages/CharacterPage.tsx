import { useMutation } from "@tanstack/react-query";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { api, errorMessage, type GameRole } from "@/api/client";
import {
  KEYS,
  useCharacters,
  useEquipmentSets,
  useGameData,
  useInvalidate,
  useTalentBuilds,
} from "@/api/hooks";
import { EquipmentPanel } from "@/components/EquipmentPanel";
import { ProgressPanel } from "@/components/ProgressPanel";
import { RecipesPanel } from "@/components/RecipesPanel";
import { TalentPanel } from "@/components/TalentPanel";
import { Portrait } from "@/components/Portrait";
import { useState } from "react";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { ClassName, GameRoleTag, LevelBadge } from "@/components/game";
import { RolesToConfirmBadge, SyncBadge } from "@/components/SyncBadge";
import { Button, Card, PageTitle, PageSkeleton, Spinner } from "@/components/ui";
import { findClass, findRace, specName } from "@/lib/game";
import { isOfficerOrAbove } from "@/lib/roles";

export function CharacterPage() {
  const id = Number(useParams().id);
  const me = useCurrentUser();
  const navigate = useNavigate();
  const invalidate = useInvalidate();
  const characters = useCharacters();
  const gamedata = useGameData();
  const sets = useEquipmentSets(id);
  const builds = useTalentBuilds(id);
  const [activeTab, setTab] = useState<"equipment" | "talents" | "recipes" | "progress">("equipment");

  const setMain = useMutation({
    mutationFn: async () => {
      const { error } = await api.POST("/api/characters/{id}/set-main/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => invalidate(KEYS.characters),
  });

  const remove = useMutation({
    mutationFn: async () => {
      const { error } = await api.DELETE("/api/characters/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: async () => {
      await invalidate(KEYS.characters);
      navigate("/roster");
    },
  });

  if (characters.isPending || gamedata.isPending) return <PageSkeleton />;
  const character = characters.data?.find((c) => c.id === id);
  if (!character) return <Navigate to="/roster" replace />;

  const playerClass = findClass(gamedata.data, character.player_class);
  const race = findRace(gamedata.data, character.race);
  const canEdit = character.owner.id === me.id || isOfficerOrAbove(me.site_role);
  // Équipement, talents et recettes viennent du jeu : seul un officier y touche à la main.
  const canEditSheet = isOfficerOrAbove(me.site_role);
  const professions = gamedata.data?.professions ?? [];

  return (
    <>
      <Link
        className="inline-flex mb-3 text-sm"
        to={me.id === character.owner.id ? "/personnages" : "/roster"}
      >
        ← {me.id === character.owner.id ? "Mes personnages" : "Roster"}
      </Link>
      <PageTitle
        actions={
          canEdit && (
            <div className="flex flex-wrap gap-2">
              {!character.is_main && (
                <Button variant="ghost" disabled={setMain.isPending} onClick={() => setMain.mutate()}>
                  Définir comme main
                </Button>
              )}
              <Link to={`/personnages/${id}/modifier`} className="action action-ghost">
                {character.source === "addon" && !canEditSheet ? "Modifier mes rôles" : "Modifier"}
              </Link>
              <Button
                variant="danger"
                disabled={remove.isPending}
                onClick={() => {
                  if (window.confirm(`Supprimer ${character.name} ?`)) remove.mutate();
                }}
              >
                Supprimer
              </Button>
            </div>
          )
        }
      >
        <span className="flex items-center gap-3">
          <Portrait slug={character.player_class} className="size-12 shrink-0" />
          <span className="min-w-0">
            <ClassName playerClass={playerClass}>{character.name}</ClassName>
            {character.surname && (
              <span className="ml-2 inline-block text-lg text-muted">{character.surname}</span>
            )}
            <span className="choices font-sans text-sm mt-1">
              {character.is_main && <span>Principal</span>}
              <SyncBadge character={character} />
              <RolesToConfirmBadge character={character} />
            </span>
          </span>
        </span>
      </PageTitle>
      {(setMain.error || remove.error) && (
        <p className="mb-4 text-sm text-danger">{errorMessage(setMain.error ?? remove.error)}</p>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[17rem_minmax(0,1fr)]">
        <Card className="space-y-3">
          <div className="between">
            <h2 className="sheet-title">
              {playerClass?.name} · <LevelBadge level={character.level ?? 1} />
            </h2>
            <div className="choices">
              <GameRoleTag role={character.main_role} />
              {character.off_role && <GameRoleTag role={character.off_role as GameRole} muted />}
            </div>
          </div>
          <p className="text-sm text-muted">
            {race?.name} · {specName(gamedata.data, character.specialization) || "Spécialisation à préciser"}{" "}
            · <Link to={"/membres/" + character.owner.id}>{character.owner.display_name}</Link>
          </p>
          {character.note && <p className="whitespace-pre-wrap text-sm">{character.note}</p>}
          <section className="border-t border-border pt-3">
            <h2 className="eyebrow">Métiers</h2>
            {character.professions?.length ? (
              <ul className="mt-3 space-y-2 text-sm">
                {character.professions.map((p) => {
                  const profession = professions.find((x) => x.slug === p.profession);
                  const spec = profession?.specializations.find((s) => s.slug === p.specialization);
                  return (
                    <li key={p.profession} className="flex items-center justify-between gap-2">
                      <Link
                        to={
                          "/recettes?metier=" + encodeURIComponent(p.profession) + "&artisan=" + character.id
                        }
                      >
                        {profession?.name ?? p.profession}
                        {spec && <span className="text-muted"> · {spec.name}</span>}
                      </Link>
                      <span className="font-mono text-muted">{p.skill}/300</span>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-muted">Aucun métier renseigné.</p>
            )}
          </section>
        </Card>
        <div className="min-w-0">
          <div className="mb-4 flex flex-wrap gap-1.5">
            {(["equipment", "progress", "talents", "recipes"] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setTab(tab)}
                className="option"
                aria-pressed={activeTab === tab}
              >
                {tab === "equipment"
                  ? "Équipement"
                  : tab === "talents"
                    ? "Talents"
                    : tab === "recipes"
                      ? "Recettes"
                      : "Progression"}
              </button>
            ))}
          </div>
          {activeTab === "equipment" ? (
            sets.isPending ? (
              <Spinner />
            ) : sets.isError ? (
              <Card role="alert">Équipement indisponible.</Card>
            ) : (
              <EquipmentPanel character={character} sets={sets.data ?? []} canEdit={canEditSheet} />
            )
          ) : activeTab === "talents" ? (
            builds.isPending ? (
              <Spinner />
            ) : (
              <TalentPanel character={character} builds={builds.data ?? []} canEdit={canEditSheet} />
            )
          ) : activeTab === "recipes" ? (
            <RecipesPanel character={character} canEdit={canEditSheet} />
          ) : (
            <ProgressPanel character={character} />
          )}
        </div>
      </div>
    </>
  );
}
