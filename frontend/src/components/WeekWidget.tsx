import { Link } from "react-router";
import { useGameData } from "@/api/hooks";
import { formatValue, useRankings } from "@/api/sync";
import { CharacterName } from "@/components/game";
import { Card, Skeleton } from "@/components/ui";
import { findClass } from "@/lib/game";
import { WEEKLY_TITLES } from "@/lib/weeklyTitles";

/** Classements provisoires de la semaine. */
export function WeekWidget() {
  const rankings = useRankings("week", "player");
  const gamedata = useGameData();
  const data = rankings.data;
  if (rankings.isPending) {
    return (
      <Card className="md:col-span-2" aria-busy="true">
        <h2 className="font-display text-lg">Futurs Roxors</h2>
        <div
          role="status"
          aria-label="Chargement des classements de la semaine"
          className="mt-4 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-3"
        >
          {WEEKLY_TITLES.map(({ key }) => (
            <div key={key} className="space-y-2">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-3 w-20" />
              <Skeleton className="h-3" />
              <Skeleton className="h-3" />
              <Skeleton className="h-3" />
            </div>
          ))}
        </div>
      </Card>
    );
  }
  if (!data || data.characters === 0) return null;
  const races = WEEKLY_TITLES.flatMap(({ category: key, label }) => {
    const category = data.categories.find((c) => c.key === key);
    return category?.entries.length ? [{ category, title: label }] : [];
  });
  if (races.length === 0) return null;
  return (
    <Card className="md:col-span-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-display text-lg">Futurs Roxors</h2>
        <span className="text-xs text-muted">
          semaine en cours, depuis lundi · provisoire, clos dimanche minuit
        </span>
      </div>
      <div className="mt-4 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">
        {races.map(({ title, category }) => (
          <div key={category.key} className="text-sm">
            <div className={category.shame ? "text-danger" : "text-gold-light"}>{title}</div>
            <div className="text-xs text-muted">{category.label}</div>
            <ol className="mt-2 space-y-1">
              {category.entries.slice(0, 3).map((e) => (
                <li key={e.user.id} className="flex justify-between gap-6">
                  <span className="truncate">
                    <span className="mr-1 inline-block w-5 text-right text-muted">{e.rank}.</span>
                    {e.character ? (
                      <Link to={`/personnages/${e.character.id}`}>
                        <CharacterName
                          name={e.character.name}
                          surname={e.character.surname}
                          playerClass={findClass(gamedata.data, e.character.player_class)}
                        />
                      </Link>
                    ) : (
                      <Link to={`/membres/${e.user.id}`}>{e.user.display_name}</Link>
                    )}
                  </span>
                  <span className="font-mono text-muted">{formatValue(category, e.value)}</span>
                </li>
              ))}
            </ol>
          </div>
        ))}
      </div>
    </Card>
  );
}
