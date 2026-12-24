import { Portrait } from "@/components/Portrait";
import { WeekWidget } from "@/components/WeekWidget";
import clsx from "clsx";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useGameData, useMembers } from "@/api/hooks";
import {
  formatValue,
  rankDelta,
  useRankings,
  type RankingBy,
  type RankingCategory,
  type RankingPeriod,
  type Rankings,
} from "@/api/sync";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { CharacterName, ClassName } from "@/components/game";
import { TitleCards } from "@/components/TitleBadges";
import { Card, PageTitle, Pill, PageSkeleton, Field, Select } from "@/components/ui";
import { findClass, formatDateTime, fullCharacterName, weekSpan } from "@/lib/game";

const PERIODS: { key: RankingPeriod; label: string }[] = [
  { key: "week", label: "Semaine en cours" },
  { key: "awards", label: "Semaine des Roxors" },
  { key: "month", label: "Mois" },
  { key: "season", label: "Saison" },
  { key: "all", label: "Total" },
];
const GROUPS: { key: RankingCategory["group"]; label: string }[] = [
  { key: "pve", label: "PvE" },
  { key: "pvp", label: "PvP" },
  { key: "gathering", label: "Récolte" },
  { key: "crafting", label: "Artisanat" },
  { key: "guild", label: "Guilde" },
];

function shortDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Europe/Paris",
  });
}

export function RankingsPage() {
  const [params, setParams] = useSearchParams();
  const period = PERIODS.find((p) => p.key === params.get("periode"))?.key ?? "week";
  const by: RankingBy = params.get("par") === "character" ? "character" : "player";
  const set = (k: string, value: string) => {
    const p = new URLSearchParams(params);
    p.set(k, value);
    setParams(p, { replace: true, preventScrollReset: true });
  };
  const [around, setAround] = useState(false);
  const [showWeek, setShowWeek] = useState(false);
  const rankings = useRankings(period, by);
  const me = useCurrentUser();

  if (rankings.isPending) return <PageSkeleton />;
  if (rankings.isError || !rankings.data)
    return <p className="text-sm text-danger">Impossible de charger les classements.</p>;
  const data = rankings.data;
  const visible = data.categories.filter((c) => c.group !== "optin");
  const active = visible.find((c) => c.key === params.get("categorie")) ?? visible[0];
  const all = active?.all_entries ?? [];
  const index = all.findIndex((e) => e.user_id === me.id);
  const self = all[index];
  const best = active?.entries.find((e) => e.user.id === me.id)?.character;
  const ahead = all
    .slice(0, index)
    .reverse()
    .find((e) => e.rank < self?.rank);
  const periodLabel = data.start
    ? `du ${shortDate(data.start)} au ${shortDate(data.end)}`
    : `depuis le début`;

  return (
    <>
      <PageTitle
        actions={
          <Field label="Période">
            <Select value={period} onChange={(e) => set("periode", e.target.value)}>
              {PERIODS.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </Select>
          </Field>
        }
      >
        Classements
      </PageTitle>
      <p className="text-sm text-muted mb-4">
        {periodLabel} · {data.players} joueurs · {data.characters} personnages{" "}
        {rankings.isFetching ? "· Actualisation…" : ""}
      </p>
      {active && (
        <div className="grid gap-4 items-start mb-5 md:grid-cols-[minmax(15rem,1fr)_minmax(0,1.65fr)]">
          <Card className="space-y-4 bg-gradient-to-br from-surface-2 to-surface">
            <Field label="Catégorie">
              <Select value={active.key} onChange={(e) => set("categorie", e.target.value)}>
                {GROUPS.map((g) => (
                  <optgroup key={g.key} label={g.label}>
                    {visible
                      .filter((c) => c.group === g.key)
                      .map((c) => (
                        <option value={c.key} key={c.key}>
                          {c.label}
                        </option>
                      ))}
                  </optgroup>
                ))}
              </Select>
            </Field>
            <div className="choices">
              <Pill active={by === "player"} onClick={() => set("par", "player")}>
                Par joueur
              </Pill>
              <Pill active={by === "character"} onClick={() => set("par", "character")}>
                Par personnage
              </Pill>
            </div>
            <div aria-live="polite" className="border-t border-border pt-3 space-y-2">
              <div className="eyebrow">{by === "player" ? "Mon classement" : "Mon meilleur personnage"}</div>
              {self ? (
                <>
                  <p className="font-display text-2xl">
                    {"#"}
                    {self.rank} / {active.total}
                  </p>
                  <div className="choices">
                    {best && <Portrait slug={best.player_class} className="size-10" />}
                    <strong>
                      {self.name || me.display_name} · {formatValue(active, self.value)}
                    </strong>
                  </div>
                  {ahead && ahead.value > 0 && self.value >= 0 && (
                    <progress
                      className="w-full"
                      aria-label="Progression vers le rang précédent"
                      value={self.value}
                      max={ahead.value}
                    />
                  )}
                  <p className="text-muted text-sm">
                    {ahead
                      ? formatValue(active, Math.abs(ahead.value - self.value)) +
                        " d’écart avec " +
                        (active.entries.find((e) => e.rank === ahead.rank)?.user.display_name ??
                          "le rang précédent")
                      : "En tête du classement"}
                  </p>
                </>
              ) : (
                <p>Tu n’es pas classé sur cette période.</p>
              )}
            </div>
          </Card>
          <div className="space-y-3 min-w-0">
            <div className="choices">
              <Pill active={!around || !self} onClick={() => setAround(false)}>
                Top 10
              </Pill>
              {self && (
                <Pill active={around} onClick={() => setAround(true)}>
                  Autour de moi
                </Pill>
              )}
            </div>
            {around && self ? (
              <Neighbors category={active} index={index} meId={me.id} />
            ) : (
              <RankingCard category={active} by={by} meId={me.id} />
            )}
          </div>
        </div>
      )}
      {data.titles.length > 0 && (
        <details className="panel my-4">
          <summary className="text-gold">Les neuf Roxors</summary>
          <TitlesRow titles={data.titles} />
        </details>
      )}
      <details className="panel my-4" onToggle={(e) => setShowWeek(e.currentTarget.open)}>
        <summary className="text-gold">Course aux titres de cette semaine</summary>
        {showWeek && <WeekWidget />}
      </details>
      <details className="panel my-4">
        <summary className="text-gold">Progression, chasse et statistiques de guilde</summary>
        <GuildProgression data={data} />

        <WantedBoard wanted={data.wanted} periodLabel={periodLabel} />

        <HuntingBoard mobs={data.mobs} meId={me.id} periodLabel={periodLabel} />

        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <LevelsCard levels={data.levels} />
          <TotalsCard totals={data.week_totals} />
        </div>
      </details>
    </>
  );
}
function Neighbors({ category, index, meId }: { category: RankingCategory; index: number; meId: number }) {
  const members = useMembers();
  const names = new Map(members.data?.map((m) => [m.id, m.display_name]));
  return (
    <section className="collection">
      <h2 className="review-line sheet-title">{category.label}</h2>
      {category.all_entries.slice(Math.max(0, index - 2), index + 3).map((entry, i) => (
        <div key={i} className={clsx("review-line", entry.user_id === meId && "bg-gold/10")}>
          <span>
            {"#"}
            {entry.rank} ·{" "}
            <Link
              to={entry.character_id ? "/personnages/" + entry.character_id : "/membres/" + entry.user_id}
            >
              {entry.name || names.get(entry.user_id) || "Membre"}
            </Link>
          </span>
          <strong>{formatValue(category, entry.value)}</strong>
        </div>
      ))}
    </section>
  );
}
function TitlesRow({ titles }: { titles: Rankings["titles"] }) {
  return (
    <section className="mb-8">
      <div className="mb-2 flex flex-wrap items-baseline gap-3">
        <h2 className="font-display text-lg">Roxors de la semaine passée</h2>
        <span className="text-xs text-muted">
          {weekSpan(titles[0].week_start)} · attribués lundi à minuit, figés ensuite
        </span>
      </div>
      <TitleCards titles={titles} showMembers />
    </section>
  );
}

function WantedBoard({ wanted, periodLabel }: { wanted: Rankings["wanted"]; periodLabel: string }) {
  const gamedata = useGameData();
  if (wanted.length === 0) return null;
  return (
    <section className="mt-8">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="font-display text-lg text-danger">
          <Link to="/wanted" className="hover:text-danger">
            Wanted — têtes mises à prix
          </Link>
        </h2>
        <span className="text-xs text-muted">
          {periodLabel} · un point par membre tué, jamais remis à zéro ·{" "}
          <Link to="/wanted">tout le détail</Link>
        </span>
      </div>
      <Card className="space-y-3 border-danger/40">
        <div className="nav-scroll -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <table className="w-full min-w-[40rem] whitespace-nowrap text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-muted">
                <th className="w-8 py-1.5 pr-2">#</th>
                <th className="py-1.5 pr-3">Ennemi</th>
                <th className="py-1.5 pr-3 text-right">Prime</th>
                <th className="py-1.5 pr-3 text-right">Abattu</th>
                <th className="py-1.5 pr-3">Dernière victime</th>
                <th className="py-1.5">Dernier chasseur</th>
              </tr>
            </thead>
            <tbody>
              {wanted.map((e, i) => (
                <tr key={e.key} className="border-t border-border/60">
                  <td className={clsx("py-1.5 pr-2", i < 3 ? "text-danger" : "text-muted")}>{i + 1}</td>
                  <td className="py-1.5 pr-3">
                    <ClassName playerClass={findClass(gamedata.data, e.class)}>{e.name}</ClassName>
                    {e.victims > 1 && <span className="ml-1 text-xs text-muted">{e.victims} victimes</span>}
                  </td>
                  <td className="py-1.5 pr-3 text-right font-mono text-danger">{e.points}</td>
                  <td className="py-1.5 pr-3 text-right font-mono">{e.kills || "—"}</td>
                  <td className="py-1.5 pr-3">
                    {e.last_death ? (
                      <>
                        <Link to={`/personnages/${e.last_death.victim.character.id}`}>
                          <CharacterName
                            name={e.last_death.victim.character.name}
                            surname={e.last_death.victim.character.surname}
                            playerClass={findClass(gamedata.data, e.last_death.victim.character.player_class)}
                          />
                        </Link>
                        <span className="text-muted">
                          {" · "}
                          {e.last_death.zone || "?"}
                          {" · "}
                          {formatDateTime(e.last_death.at)}
                        </span>
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-1.5">
                    {e.last_kill ? (
                      <>
                        <Link to={`/membres/${e.last_kill.by.user.id}`}>
                          {e.last_kill.by.user.display_name}
                        </Link>
                        <span className="text-muted">
                          {" · "}
                          {formatDateTime(e.last_kill.at)}
                        </span>
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted">
          Lu par l'addon : le tueur d'un membre (joueur ciblé) et les joueurs abattus (message de victoire
          honorable). Un kill compte une fois par minute pour tout le groupe ; un PNJ homonyme se retire
          depuis l'administration.
        </p>
      </Card>
    </section>
  );
}

function RankingCard({ category, by, meId }: { category: RankingCategory; by: RankingBy; meId: number }) {
  const gamedata = useGameData();
  const mine = category.all_entries.filter((e) => e.user_id === meId);

  const myHidden = by === "player" && !category.entries.some((e) => e.user.id === meId) ? mine : [];
  return (
    <Card className={clsx("space-y-2", category.shame && "border-danger/40")}>
      <div className="flex items-baseline justify-between gap-2">
        <h2 className={clsx("font-display text-lg", category.shame && "text-danger")}>{category.label}</h2>
        <span className="text-xs uppercase tracking-wide text-muted">
          {GROUPS.find((g) => g.key === category.group)?.label}
        </span>
      </div>
      {category.entries.length === 0 ? (
        <p className="text-sm text-muted">Personne pour l'instant sur cette période.</p>
      ) : (
        <table className="w-full text-sm">
          <tbody>
            {category.entries.map((e) => {
              const delta = rankDelta(e);
              const isMe = e.user.id === meId;
              const key = `${e.user.id}-${e.character?.id ?? ""}`;

              return (
                <tr
                  key={key}
                  className={clsx("border-b border-border/60 last:border-0", isMe && "bg-surface-2/60")}
                >
                  <td
                    className={clsx(
                      "w-8 py-1.5 pr-2",
                      e.rank <= 3 && !category.shame
                        ? "text-gold-light"
                        : category.shame && e.rank <= 3
                          ? "text-danger"
                          : "text-muted",
                    )}
                  >
                    {e.rank}
                  </td>
                  <td className="py-2 [overflow-wrap:anywhere]">
                    <div className="flex items-center gap-2">
                      {e.character && <Portrait className="size-8" slug={e.character.player_class} />}
                      <div className="min-w-0">
                        {e.character && (
                          <Link className="block" to={"/personnages/" + e.character.id}>
                            <ClassName playerClass={findClass(gamedata.data, e.character.player_class)}>
                              {fullCharacterName(e.character)}
                            </ClassName>
                          </Link>
                        )}
                        <Link
                          className={clsx(e.character && "text-xs text-muted", isMe && "text-gold")}
                          to={"/membres/" + e.user.id}
                        >
                          {isMe
                            ? "Toi"
                            : e.character && e.character.name === e.user.display_name
                              ? (findClass(gamedata.data, e.character.player_class)?.name ??
                                e.user.display_name)
                              : e.user.display_name}
                        </Link>
                      </div>
                    </div>
                    {e.since && (
                      <span className="ml-1 text-[11px] text-muted">depuis le {shortDate(e.since)}</span>
                    )}
                  </td>
                  <td className="whitespace-nowrap py-1.5 pl-2 text-right font-mono">
                    {formatValue(category, e.value)}
                  </td>
                  <td
                    className={clsx(
                      "w-14 py-1.5 text-right text-xs",
                      delta.tone === "up" && "text-success",
                      delta.tone === "down" && "text-danger",
                      (delta.tone === "same" || delta.tone === "new") && "text-muted",
                    )}
                  >
                    {delta.text}
                  </td>
                </tr>
              );
            })}
            {myHidden.map((m) => (
              <tr key={`me-${m.user_id}`} className="border-t border-gold/30 bg-surface-2/60">
                <td className="w-8 py-1.5 pr-2 text-muted">{m.rank}</td>
                <td className="py-1.5 font-medium text-gold-light">Toi</td>
                <td className="py-1.5 text-right font-mono">{formatValue(category, m.value)}</td>
                <td />
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {category.total > category.entries.length && (
        <p className="text-xs text-muted">{category.total} classés au total.</p>
      )}
    </Card>
  );
}

function GuildProgression({ data }: { data: Rankings }) {
  const [slug, setSlug] = useState<string | null>(null);
  if (data.progression.length === 0) return null;
  const current = data.progression.find((p) => p.slug === slug) ?? data.progression[0];
  return (
    <section className="mt-8">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-lg">Progression de guilde</h2>
        <div className="flex flex-wrap gap-1.5">
          {data.progression.map((p) => (
            <Pill key={p.slug} active={current.slug === p.slug} onClick={() => setSlug(p.slug)}>
              {p.name}
            </Pill>
          ))}
        </div>
      </div>
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap justify-between gap-x-3 text-sm">
              <span>
                {current.killed} boss sur {current.total} tués par la guilde
              </span>
              {current.first_clear && (
                <span className="text-muted">instance terminée le {shortDate(current.first_clear)}</span>
              )}
            </div>
            <div className="h-2.5 overflow-hidden rounded bg-bg">
              <div
                className="h-full bg-gold"
                style={{ width: `${Math.round((100 * current.killed) / Math.max(1, current.total))}%` }}
              />
            </div>
          </div>
        </div>
        <div className="nav-scroll -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <table className="w-full min-w-[36rem] whitespace-nowrap text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-muted">
                <th className="py-1.5 pr-3">Boss</th>
                <th className="py-1.5 pr-3">Premier kill de la guilde</th>
                <th className="py-1.5 pr-3 text-right">Kills</th>
                <th className="py-1.5 pr-3">Dernier kill</th>
                <th className="py-1.5 text-right">Guildiens</th>
              </tr>
            </thead>
            <tbody>
              {current.bosses.map((b) => (
                <tr key={b.id} className={clsx("border-t border-border/60", b.kills === 0 && "text-muted")}>
                  <td className="py-1.5 pr-3">{b.name}</td>
                  <td className="py-1.5 pr-3">{b.first_kill ? shortDate(b.first_kill) : "—"}</td>
                  <td className="py-1.5 pr-3 text-right font-mono">{b.kills || "—"}</td>
                  <td className="py-1.5 pr-3">{b.last_kill ? formatDateTime(b.last_kill) : "—"}</td>
                  <td className="py-1.5 text-right">{b.best_group || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted">
          Un kill compte pour la guilde quand au moins 5 joueurs du site étaient dans le groupe.
        </p>
      </Card>
    </section>
  );
}

function HuntingBoard({
  mobs,
  meId,
  periodLabel,
}: {
  mobs: Rankings["mobs"];
  meId: number;
  periodLabel: string;
}) {
  const gamedata = useGameData();
  const [expanded, setExpanded] = useState(false);
  if (mobs.length === 0) return null;
  const shown = expanded ? mobs : mobs.slice(0, 15);
  return (
    <section className="mt-8">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="font-display text-lg">Tableau de chasse de la guilde</h2>
        <span className="text-xs text-muted">
          {periodLabel} · toute créature frappée dans les 15 s avant sa mort
        </span>
      </div>
      <Card className="space-y-3">
        <div className="nav-scroll -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <table className="w-full min-w-[36rem] whitespace-nowrap text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-muted">
                <th className="w-8 py-1.5 pr-2">#</th>
                <th className="py-1.5 pr-3">Créature</th>
                <th className="py-1.5 pr-3 text-right">Kills</th>
                <th className="py-1.5 pr-3 text-right">Chasseurs</th>
                <th className="py-1.5 pr-3">Meilleur chasseur</th>
                <th className="py-1.5">Dernier kill</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((m, i) => {
                const isMe = m.top?.user.id === meId;
                return (
                  <tr key={m.key} className="border-t border-border/60">
                    <td className={clsx("py-1.5 pr-2", i < 3 ? "text-gold-light" : "text-muted")}>{i + 1}</td>
                    <td className="py-1.5 pr-3">{m.name}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{m.kills}</td>
                    <td className="py-1.5 pr-3 text-right text-muted">{m.hunters}</td>
                    <td className="py-1.5 pr-3">
                      {m.top ? (
                        <>
                          <Link
                            to={`/membres/${m.top.user.id}`}
                            className={clsx(isMe && "font-medium text-gold-light")}
                          >
                            {isMe ? "Toi" : m.top.user.display_name}
                          </Link>
                          <span className="text-muted">
                            {" · "}
                            <Link to={`/personnages/${m.top.character.id}`}>
                              <CharacterName
                                name={m.top.character.name}
                                surname={m.top.character.surname}
                                playerClass={findClass(gamedata.data, m.top.character.player_class)}
                              />
                            </Link>
                            {" · "}
                            <span className="font-mono">{m.top.kills}</span>
                          </span>
                        </>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="py-1.5 text-muted">{m.last_kill ? formatDateTime(m.last_kill) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {mobs.length > 15 && (
          <button
            type="button"
            className="text-sm text-muted hover:text-text"
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "Voir moins" : `Voir les ${mobs.length} créatures`}
          </button>
        )}
      </Card>
    </section>
  );
}

function LevelsCard({ levels }: { levels: Rankings["levels"] }) {
  const max = Math.max(1, ...levels.map((l) => l.count));
  const total = levels.reduce((sum, l) => sum + l.count, 0);
  return (
    <Card className="space-y-3">
      <div className="flex items-baseline justify-between">
        <h2 className="font-display text-lg">Niveaux du roster</h2>
        <span className="text-xs text-muted">{total} personnages</span>
      </div>
      <div className="flex h-44 items-stretch gap-2">
        {levels.map((l) => {
          const height = `${Math.max(l.count > 0 ? 4 : 1, Math.round((100 * l.count) / max))}%`;
          const is60 = l.label === "60";
          return (
            <div key={l.label} className="flex flex-1 flex-col items-center gap-1">
              <div className="flex w-full flex-1 flex-col justify-end">
                <div className={clsx("mb-1 text-center text-xs", is60 ? "text-gold-light" : "text-muted")}>
                  {l.count || ""}
                </div>
                <div
                  className={clsx("w-full rounded-t", is60 ? "bg-gold" : "bg-border")}
                  style={{ height }}
                  title={`${l.count} personnage${l.count > 1 ? "s" : ""}`}
                />
              </div>
              <span className="text-xs text-muted">{l.label}</span>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

const TOTAL_LABELS: Record<string, string> = {
  boss_kills: "Boss tués",
  dungeons_done: "Donjons terminés",
  kills: "Créatures tuées",
  bg_played: "BG joués",
  gathering_total: "Ressources récoltées",
  crafted_total: "Objets fabriqués",
  deaths: "Morts",
};

function TotalsCard({ totals }: { totals: Record<string, number> }) {
  return (
    <Card className="space-y-3">
      <h2 className="font-display text-lg">Totaux de la guilde cette semaine</h2>
      <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        {Object.entries(TOTAL_LABELS).map(([key, label]) => (
          <div key={key} className="flex justify-between border-b border-border/60 py-1">
            <dt className="text-muted">{label}</dt>
            <dd className={clsx("font-mono", key === "deaths" && "text-danger")}>{totals[key] ?? 0}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted">
        Joueurs sans l'addon : non comptés. Arrivés en cours de période : marqués « depuis le ».
      </p>
    </Card>
  );
}
