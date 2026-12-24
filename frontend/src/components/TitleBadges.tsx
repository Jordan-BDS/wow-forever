import { Link } from "react-router";
import type { WeeklyTitle } from "@/api/sync";
import { ClassName } from "@/components/game";
import { weekSpan } from "@/lib/game";
import { WEEKLY_TITLES } from "@/lib/weeklyTitles";
import { Icon } from "./Icon";
import { Portrait } from "./Portrait";

export function TitleCards({
  titles,
  showMembers = false,
}: {
  titles: WeeklyTitle[];
  showMembers?: boolean;
}) {
  if (!titles.length) return null;
  const winners = new Map(titles.map((t) => [t.key, t]));
  return (
    <ul className="awards" aria-label={weekSpan(titles[0].week_start)}>
      {WEEKLY_TITLES.map(({ key, label, unit, category }) => {
        const title = winners.get(key);
        const character = title?.character;
        return (
          <li className="award" key={key}>
            {character ? (
              <Portrait slug={character.player_class} className="size-11" />
            ) : (
              <span className="medallion">
                <Icon name="cup" size={20} />
              </span>
            )}
            <div className="min-w-0">
              <Link
                className="text-xs font-medium text-gold hover:underline"
                to={`/classements?periode=awards&categorie=${category}`}
              >
                {title?.label ?? label}
              </Link>
              {title ? (
                <>
                  <Link
                    to={character ? `/personnages/${character.id}` : `/membres/${title.user.id}`}
                    aria-label={character?.surname ? `${character.name} ${character.surname}` : undefined}
                    className="block font-display text-lg text-text hover:underline [overflow-wrap:anywhere]"
                  >
                    <ClassName playerClass={character ?? undefined}>
                      {character?.name ?? title.user.display_name}
                    </ClassName>
                    {showMembers && character?.surname && (
                      <span className="font-sans text-xs text-muted"> {character.surname}</span>
                    )}
                  </Link>
                  <p className="text-xs text-muted">
                    {title.value.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} {unit}
                    {showMembers && character && (
                      <>
                        {" "}
                        · <Link to={`/membres/${title.user.id}`}>{title.user.display_name}</Link>
                      </>
                    )}
                  </p>
                </>
              ) : (
                <p className="text-sm text-muted">Non attribué</p>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
