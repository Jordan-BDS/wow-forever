import { Portrait } from "@/components/Portrait";
import { Link } from "react-router";
import type { Character, GameRole } from "@/api/client";
import { useCharacters, useGameData } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { CharacterName, GameRoleTag, LevelBadge } from "@/components/game";
import { RolesToConfirmBadge, SyncBadge } from "@/components/SyncBadge";
import { PageTitle, PageSkeleton } from "@/components/ui";
import { findClass, findRace, specName } from "@/lib/game";

/** Mes personnages en cartes, avec une carte « + » pour en créer un. */
export function CharactersPage() {
  const me = useCurrentUser();
  const characters = useCharacters();
  const gamedata = useGameData();

  if (characters.isPending || gamedata.isPending) return <PageSkeleton />;
  const mine = (characters.data ?? [])
    .filter((c) => c.owner.id === me.id)
    .sort((a, b) => Number(b.is_main) - Number(a.is_main) || (b.level ?? 0) - (a.level ?? 0));

  return (
    <>
      <PageTitle
        actions={
          <Link className="text-sm" to="/profil">
            Mon profil →
          </Link>
        }
      >
        Mes personnages
      </PageTitle>
      <div className="grid gap-4 md:grid-cols-2">
        {mine.map((character) => (
          <CharacterCard key={character.id} character={character} gamedata={gamedata.data} />
        ))}
        <Link
          to="/profil"
          className="flex min-h-32 flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed border-border bg-surface/40 px-4 text-center text-muted transition hover:border-gold hover:text-gold"
        >
          <span className="text-2xl leading-none">⇄</span>
          <span className="text-sm">
            {mine.length === 0 ? "Ton personnage arrive du jeu" : "Un autre personnage ? Il arrive du jeu"}
          </span>
          <span className="text-xs">
            Installe l'addon et le compagnon depuis ton profil, coche « Envoyer ce personnage ».
          </span>
        </Link>
      </div>
      <p className="mt-6 text-sm text-muted">
        Les personnages de toute la guilde sont dans le <Link to="/roster">roster</Link>.
      </p>
    </>
  );
}

function CharacterCard({
  character,
  gamedata,
}: {
  character: Character;
  gamedata: ReturnType<typeof useGameData>["data"];
}) {
  const playerClass = findClass(gamedata, character.player_class);
  const race = findRace(gamedata, character.race);
  const professions = (character.professions ?? []).map((p) => {
    const profession = gamedata?.professions.find((x) => x.slug === p.profession);
    return `${profession?.name ?? p.profession} ${p.skill}`;
  });
  return (
    <div className="panel flex flex-col gap-3 text-text">
      <Link className="text-text" to={`/personnages/${character.id}`}>
        <div className="flex flex-wrap items-center gap-3">
          <Portrait slug={character.player_class} className="size-12" />
          <div className="min-w-[100px] flex-1">
            <CharacterName
              name={character.name}
              surname={character.surname}
              playerClass={playerClass}
              className="block font-display text-xl [overflow-wrap:anywhere]"
            />
            <div className="text-xs text-muted">
              {race?.name} · {playerClass?.name}
              {character.specialization && ` · ${specName(gamedata, character.specialization)}`}
            </div>
          </div>
          <div className="flex flex-col items-end gap-1">
            <LevelBadge level={character.level ?? 1} />
            {character.is_main && (
              <span className="rounded border border-gold/50 px-1.5 text-[10px] text-gold">Principal</span>
            )}
            <SyncBadge character={character} compact />
            <RolesToConfirmBadge character={character} />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3 text-sm">
          <GameRoleTag role={character.main_role} />
          {character.off_role && (
            <>
              <span className="text-muted">/</span>
              <GameRoleTag role={character.off_role as GameRole} muted />
            </>
          )}
          <div className="ml-auto text-xs text-muted">
            {professions.length > 0 ? professions.join(" · ") : "Aucun métier renseigné"}
          </div>
        </div>
      </Link>
      <div className="choices mt-auto">
        <Link
          className={character.roles_confirmed === false ? "action action-primary" : "option"}
          to={`/personnages/${character.id}/modifier`}
        >
          {character.roles_confirmed === false ? "Confirmer le rôle" : "Rôles et note"}
        </Link>
        <Link to={`/personnages/${character.id}`}>Ouvrir la fiche →</Link>
      </div>
    </div>
  );
}
