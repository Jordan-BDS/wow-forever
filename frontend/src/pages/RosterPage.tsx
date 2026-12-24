import { Portrait } from "@/components/Portrait";
import { Fragment, useMemo, useState } from "react";
import { Link } from "react-router";
import type { Character, GameRole } from "@/api/client";
import { useCharacters, useGameData } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { CharacterName, ClassDot, ClassName, GameRoleTag } from "@/components/game";
import { Card, Field, Input, PageTitle, Select, PageSkeleton, Pill } from "@/components/ui";
import { GAME_ROLES, ROLE_LABEL, findClass, specName } from "@/lib/game";
import { isOfficerOrAbove } from "@/lib/roles";
import { COMPOSITION_MODES, type CompositionMode, groupByOwner, summarize } from "@/lib/roster";
import { normalizeText } from "@/lib/search";
export function RosterPage() {
  const characters = useCharacters();
  const gamedata = useGameData();
  const me = useCurrentUser();
  const [classFilter, setClassFilter] = useState("");
  const [roleFilter, setRoleFilter] = useState<GameRole | "">("");
  const [minLevel, setMinLevel] = useState(1);
  const [mode, setMode] = useState<CompositionMode>("mains");
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [query, setQuery] = useState("");
  const [showAll, setShowAll] = useState(false);
  const groups = useMemo(() => {
    const list = (characters.data ?? []).filter(
      (c) =>
        normalizeText(
          [
            c.name,
            c.surname,
            c.owner.display_name,
            findClass(gamedata.data, c.player_class)?.name,
            ...(c.professions ?? []).map(
              (p) => gamedata.data?.professions.find((j) => j.slug === p.profession)?.name ?? p.profession,
            ),
          ].join(" "),
        ).includes(normalizeText(query)) &&
        (!classFilter || c.player_class === classFilter) &&
        (!roleFilter || c.main_role === roleFilter || c.off_role === roleFilter) &&
        (c.level ?? 1) >= minLevel,
    );
    return groupByOwner(list);
  }, [characters.data, classFilter, roleFilter, minLevel, query, gamedata.data]);

  const composition = useMemo(() => summarize(characters.data ?? [], mode), [characters.data, mode]);

  const toggle = (ownerId: number) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(ownerId)) next.delete(ownerId);
      else next.add(ownerId);
      return next;
    });

  if (characters.isPending || gamedata.isPending) return <PageSkeleton />;

  return (
    <>
      <PageTitle
        actions={
          <div className="choices">
            <Link to="/agenda/nouveau">Préparer le raid →</Link>
            {isOfficerOrAbove(me.site_role) && (
              <Link className="action action-primary" to="/personnages/nouveau">
                Saisir un personnage
              </Link>
            )}
          </div>
        }
      >
        Roster de la guilde
      </PageTitle>

      <div className="panel mb-4 space-y-3">
        <Field label="Personnage, joueur ou métier">
          <Input
            type="search"
            placeholder="Nom, reroll, alchimie…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </Field>
        <div className="choices text-sm">
          <div role="group" aria-label="Rôle" className="flex flex-wrap gap-1.5">
            <Pill active={!roleFilter} onClick={() => setRoleFilter("")}>
              Tous
            </Pill>
            {GAME_ROLES.map((r) => (
              <Pill key={r} active={r === roleFilter} onClick={() => setRoleFilter(r)}>
                {r === "heal" ? "Soins" : ROLE_LABEL[r]}
              </Pill>
            ))}
          </div>
          <Select value={classFilter} onChange={(e) => setClassFilter(e.target.value)} aria-label="Classe">
            <option value="">Toutes les classes</option>
            {gamedata.data?.classes.map((c) => (
              <option key={c.slug} value={c.slug}>
                {c.name}
              </option>
            ))}
          </Select>
          <label className="flex items-center gap-2 text-muted">
            Niveau ≥
            <input
              type="number"
              min={1}
              max={60}
              value={minLevel}
              onChange={(e) => setMinLevel(Number(e.target.value) || 1)}
              className="w-16 rounded-md border border-border bg-bg px-2 py-1 text-text"
            />
          </label>
          <label className="choices cursor-pointer">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(e) => {
                setShowAll(e.target.checked);
                setExpanded(new Set());
              }}
            />
            Inclure les rerolls
          </label>
          <span className="ml-auto text-muted">
            {groups.length} joueur{groups.length > 1 && "s"}
          </span>
        </div>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[1fr_300px]">
        <div className="collection">
          {groups.length === 0 ? (
            <p className="p-5 text-sm text-muted">
              {characters.data?.length ? (
                "Aucun personnage ne correspond aux filtres."
              ) : (
                <>
                  Aucun personnage synchronisé. <Link to="/profil">Configurer l’addon et le compagnon</Link>
                </>
              )}
            </p>
          ) : (
            <>
              {groups.map(({ main, alts }) => (
                <Fragment key={main.owner.id}>
                  <CharacterRow character={main} gamedata={gamedata.data}>
                    {!showAll && alts.length > 0 && (
                      <button
                        type="button"
                        onClick={() => toggle(main.owner.id)}
                        className="rounded-md border border-border p-2 text-xs text-muted hover:bg-surface-2"
                        aria-label={`Personnages secondaires de ${main.owner.display_name}`}
                        aria-expanded={expanded.has(main.owner.id)}
                      >
                        +{alts.length} reroll{alts.length > 1 ? "s" : ""}{" "}
                        {expanded.has(main.owner.id) ? "▴" : "▾"}
                      </button>
                    )}
                  </CharacterRow>
                  {(showAll || expanded.has(main.owner.id)) &&
                    alts.map((alt) => (
                      <CharacterRow key={alt.id} character={alt} gamedata={gamedata.data} isAlt />
                    ))}
                </Fragment>
              ))}
            </>
          )}
        </div>
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg">Composition</h2>
            <div className="flex flex-wrap rounded-md border border-border text-xs">
              {COMPOSITION_MODES.map((m) => (
                <button
                  key={m.value}
                  type="button"
                  aria-pressed={mode === m.value}
                  onClick={() => setMode(m.value)}
                  className={
                    mode === m.value
                      ? "bg-surface-2 px-2 py-1 text-text"
                      : "px-2 py-1 text-muted hover:text-text"
                  }
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
          <div className="mb-4 grid grid-cols-3 gap-2 text-center">
            {GAME_ROLES.map((role) => (
              <div key={role} className="rounded-md border border-border bg-bg p-2">
                <div className="text-2xl font-semibold">{composition.roles[role]}</div>
                <GameRoleTag role={role} />
              </div>
            ))}
          </div>
          <ul className="space-y-1 text-sm">
            {gamedata.data?.classes
              .filter((c) => composition.classes[c.slug])
              .map((c) => (
                <li key={c.slug} className="flex items-center justify-between">
                  <span className="flex items-center gap-2">
                    <ClassDot playerClass={c} />
                    <ClassName playerClass={c}>{c.name}</ClassName>
                  </span>
                  <span className="text-muted">{composition.classes[c.slug]}</span>
                </li>
              ))}
            {composition.total === 0 && <li className="text-muted">Rien à afficher.</li>}
          </ul>
          <p className="mt-3 text-xs text-muted">{composition.total} personnage(s) comptés.</p>
        </Card>
      </div>
    </>
  );
}

function CharacterRow({
  character,
  gamedata,
  isAlt,
  children,
}: {
  character: Character;
  gamedata: ReturnType<typeof useGameData>["data"];
  isAlt?: boolean;
  children?: React.ReactNode;
}) {
  const playerClass = findClass(gamedata, character.player_class);
  const professions = character.professions
    ?.map((p) => gamedata?.professions.find((m) => m.slug === p.profession)?.name ?? p.profession)
    .join(" · ");
  return (
    <div
      className={
        isAlt
          ? "flex flex-wrap items-center gap-3 bg-bg/50 py-3 pl-6 pr-3"
          : "flex flex-wrap items-center gap-3 p-3 sm:p-4"
      }
    >
      <Link
        to={`/personnages/${character.id}`}
        className="group flex min-w-[108px] flex-1 items-center gap-3 text-text"
      >
        <Portrait slug={character.player_class} className="size-9" />
        <div className="min-w-0">
          <CharacterName
            name={character.name}
            surname={character.surname}
            playerClass={playerClass}
            className="block text-[15px] group-hover:underline [overflow-wrap:anywhere] max-sm:[&>span]:hidden"
          />
          <p className="text-xs text-muted">
            {playerClass?.name} · Niv. {character.level ?? 1}
            {!character.is_main && " · Reroll"}
            <span className="hidden sm:inline">
              {character.specialization && " · " + specName(gamedata, character.specialization)}
            </span>
          </p>
        </div>
      </Link>
      <div className="hidden min-w-0 flex-1 text-xs sm:block">
        <Link to={`/membres/${character.owner.id}`} className="text-text hover:text-gold">
          {character.owner.display_name}
        </Link>
        <p className="text-muted">{professions}</p>
      </div>
      <div className="grid gap-1">
        <GameRoleTag role={character.main_role} />
        {character.off_role && <GameRoleTag role={character.off_role} muted />}
      </div>
      {children}
    </div>
  );
}
