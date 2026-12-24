import { Portrait } from "./Portrait";
import { Link } from "react-router";
import { useGameData } from "@/api/hooks";
import type { GuildMob, WantedEnemy, WeeklyTitle } from "@/api/sync";
import { CharacterName, ClassName } from "@/components/game";
import { findClass } from "@/lib/game";

type Theme = { accent: string; glow: string; icon: React.ReactNode; unit: string };

const units: Record<string, string> = {
  gathering: "ressources",
  bg: "joueurs tués",
  boss: "boss tués",
  kills: "créatures tuées",
  shame: "morts",
  crafting: "objets",
  quests: "quêtes",
  fishing: "poissons",
  bounty: "points de prime",
};

export function Award({ title }: { title: WeeklyTitle }) {
  const gamedata = useGameData();
  const { character, user, label, key, value } = title;
  const pc = character ? findClass(gamedata.data, character.player_class) : undefined;
  return (
    <div className="award">
      <Portrait slug={character?.player_class} className="size-11" />
      <div className="min-w-0">
        <p className="text-xs font-medium text-gold">{label}</p>
        <Link
          to={character ? `/personnages/${character.id}` : `/membres/${user.id}`}
          className="block font-display text-lg text-text hover:underline [overflow-wrap:anywhere]"
        >
          <ClassName playerClass={pc}>{character?.name ?? user.display_name}</ClassName>
        </Link>
        <p className="text-xs text-muted">
          {value.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} {units[key]}
        </p>
      </div>
    </div>
  );
}
const Skull = (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M12 2a8 8 0 0 0-8 8c0 2.6 1.2 4.9 3 6.3V19a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2v-2.7A8 8 0 0 0 12 2Z" />
    <circle cx="9" cy="11" r="1.5" />
    <circle cx="15" cy="11" r="1.5" />
    <path d="M10 17h4" />
  </svg>
);

const Paw = (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <circle cx="6" cy="9" r="2" />
    <circle cx="18" cy="9" r="2" />
    <circle cx="9.5" cy="4.5" r="2" />
    <circle cx="14.5" cy="4.5" r="2" />
    <path d="M12 10c-3 0-6 3-6 6a3 3 0 0 0 4 3c.7-.3 1.3-.5 2-.5s1.3.2 2 .5a3 3 0 0 0 4-3c0-3-3-6-6-6Z" />
  </svg>
);

const MOB_THEME: Theme = { accent: "#c47bff", glow: "rgba(196,123,255,.25)", icon: Paw, unit: "fois tué" };
const WANTED_THEME: Theme = {
  accent: "#ff5c5c",
  glow: "rgba(255,92,92,.25)",
  icon: Skull,
  unit: "points de prime",
};

/** Cartes des Roxors de la semaine passée : icône, accent, gagnant en grand, personnage à la couleur de classe.
 *  Avec `mob`, une carte de plus : la créature la plus tuée par la guilde cette semaine-là ; avec `wanted`, la
 *  tête la plus mise à prix depuis le début (la prime n'est jamais remise à zéro). */
export function TitleCards({
  titles,
  mob,
  wanted,
}: {
  titles: WeeklyTitle[];
  mob?: GuildMob | null;
  wanted?: WantedEnemy | null;
}) {
  const gamedata = useGameData();
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {titles.map((t) => (
        <div className="panel grid gap-2" key={t.key}>
          <Award title={t} />
          {t.character && (
            <Link className="text-xs" to={`/membres/${t.user.id}`}>
              {t.user.display_name} · {t.character.name} {t.character.surname}
            </Link>
          )}
        </div>
      ))}
      {mob && (
        <div
          className="relative overflow-hidden rounded-lg border bg-surface p-4"
          style={{
            borderColor: MOB_THEME.accent,
            backgroundImage: `radial-gradient(circle at 100% 0%, ${MOB_THEME.glow}, transparent 60%)`,
          }}
        >
          <div className="flex items-start gap-3">
            <span
              className="flex size-11 shrink-0 items-center justify-center rounded-full border-2 bg-bg [&>svg]:size-6"
              style={{ borderColor: MOB_THEME.accent, color: MOB_THEME.accent }}
            >
              {MOB_THEME.icon}
            </span>
            <div className="min-w-0">
              <div className="text-[11px] uppercase tracking-[.14em]" style={{ color: MOB_THEME.accent }}>
                Souffre-douleur
              </div>
              <div className="truncate font-display text-xl leading-tight text-text">{mob.name}</div>
              <div className="mt-0.5 font-mono text-sm" style={{ color: MOB_THEME.accent }}>
                {mob.kills} {MOB_THEME.unit}
              </div>
              {mob.top && (
                <div className="text-sm">
                  <span className="text-muted">surtout par </span>
                  <Link to={`/personnages/${mob.top.character.id}`}>
                    <CharacterName
                      name={mob.top.character.name}
                      surname={mob.top.character.surname}
                      playerClass={findClass(gamedata.data, mob.top.character.player_class)}
                    />
                  </Link>
                  <span className="text-muted"> ({mob.top.kills})</span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
      {wanted && (
        <div
          className="relative overflow-hidden rounded-lg border bg-surface p-4"
          style={{
            borderColor: WANTED_THEME.accent,
            backgroundImage: `radial-gradient(circle at 100% 0%, ${WANTED_THEME.glow}, transparent 60%)`,
          }}
        >
          <div className="flex items-start gap-3">
            <span
              className="flex size-11 shrink-0 items-center justify-center rounded-full border-2 bg-bg [&>svg]:size-6"
              style={{ borderColor: WANTED_THEME.accent, color: WANTED_THEME.accent }}
            >
              {WANTED_THEME.icon}
            </span>
            <div className="min-w-0">
              <div className="text-[11px] uppercase tracking-[.14em]" style={{ color: WANTED_THEME.accent }}>
                Tête mise à prix
              </div>
              <div className="truncate font-display text-xl leading-tight text-text">
                <ClassName playerClass={findClass(gamedata.data, wanted.class)}>{wanted.name}</ClassName>
              </div>
              <div className="mt-0.5 font-mono text-sm" style={{ color: WANTED_THEME.accent }}>
                {wanted.points} {WANTED_THEME.unit}
              </div>
              <div className="text-sm text-muted">
                {wanted.victims} membre{wanted.victims > 1 ? "s" : ""} tué{wanted.victims > 1 ? "s" : ""}
                {wanted.kills > 0 ? ` · abattu ${wanted.kills} fois` : " · jamais abattu"}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
