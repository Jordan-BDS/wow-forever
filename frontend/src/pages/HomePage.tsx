import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useBounties, rewardParts } from "@/api/bounties";
import type { GuildEvent } from "@/api/client";
import { usePolls, useEvents } from "@/api/hooks";
import { useRankings } from "@/api/sync";
import { useGuild } from "@/api/guild";
import { EventRow, RoleSummary, SignupBadge, EventVista } from "@/components/EventBits";
import { Icon, type IconName } from "@/components/Icon";
import { LaunchCountdown } from "@/components/LaunchCountdown";
import { Award } from "@/components/TitleBadges";
import { Card, Skeleton } from "@/components/ui";
import { confirmedLabel, EVENT_KIND_LABEL, eventDay, formatTime } from "@/lib/events";
import { formatRemaining, weekSpan } from "@/lib/game";
import { launchPhase } from "@/lib/launch";
import city from "@/assets/bg.webp";

function Heading({
  icon,
  children,
  to,
  more,
}: {
  icon: IconName;
  children: ReactNode;
  to?: string;
  more?: string;
}) {
  return (
    <div className="home-heading">
      <h2>
        <Icon name={icon} size={21} className="text-gold" />
        {children}
      </h2>
      {to && (
        <Link to={to}>
          {more}
          <Icon name="arrow" size={15} />
        </Link>
      )}
    </div>
  );
}

function Spotlight({ event }: { event?: GuildEvent }) {
  const guild = useGuild();
  const to = event ? `/agenda/${event.id}` : "/agenda/nouveau";
  return (
    <section className="spotlight">
      {event ? (
        <EventVista event={event} />
      ) : (
        <img className="vista" alt="" fetchPriority="high" src={city} />
      )}
      <div className="story">
        <div className="eyebrow">
          <Icon name={event ? "swords" : "guild"} />
          {event ? "Prochaine sortie" : "Bienvenue"}
        </div>
        <h1>{event?.title || guild.data?.name || "WoW Forever"}</h1>
        {event ? (
          <div className="spot-meta">
            <time dateTime={event.starts_at}>
              <Icon name="calendar" size={16} className="text-gold" />
              {eventDay(event.starts_at)} à {formatTime(event.starts_at)}
            </time>
            <span>
              {EVENT_KIND_LABEL[event.kind]} {event.max_size}
            </span>
            {event.min_level && <span>Niveau {event.min_level}</span>}
          </div>
        ) : (
          <p>Aucune sortie prévue. Où est-ce qu’on emmène les zouaves ?</p>
        )}
        <div className="story-actions">
          {(!event || event.signups_open) && (
            <Link
              className="action action-primary"
              to={event ? to + "?repondre=1" : to}
              state={{ fromHome: true }}
            >
              <Icon name={event ? "accept" : "plus"} />
              {event ? (event.my_signup ? "Modifier ma réponse" : "Répondre") : "Organiser une sortie"}
            </Link>
          )}
          <Link
            to={event ? to : "/agenda"}
            state={{ fromHome: true }}
            className="inline-flex min-h-10 items-center gap-2 font-medium text-text"
          >
            {!event ? "Agenda" : event.kind === "raid" ? "Voir le raid" : "Voir la sortie"}{" "}
            <Icon name="arrow" size={15} />
          </Link>
        </div>
      </div>
      {event && (
        <div className="capacity">
          {(event.my_signup || !event.signups_open) && <SignupBadge event={event} />}
          <strong>{confirmedLabel(event)}</strong>
          <RoleSummary event={event} />
        </div>
      )}
    </section>
  );
}

function Dispatch({
  icon,
  to,
  tag,
  children,
  sub,
}: {
  icon: "vote" | "hunt";
  to: string;
  tag: string;
  children: ReactNode;
  sub: string;
}) {
  return (
    <Link to={to} className="panel clickable dispatch">
      <span className={icon === "hunt" ? "medallion target" : "medallion"}>
        <Icon name={icon} size={23} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="eyebrow">{tag}</span>
        <strong className="block font-semibold">{children}</strong>
        <span className="event-meta">{sub}</span>
      </span>
      <Icon name="next" size={16} className="shrink-0 text-muted" />
    </Link>
  );
}

function GuildNews() {
  const polls = usePolls();
  const bounties = useBounties();
  const open = (polls.data ?? []).filter((p) => p.status === "proposals" || p.status === "votes");
  const poll = open.find((p) => !p.my_vote_count) ?? open[0];
  const latest = bounties.data?.bounties
    .filter((b) => b.status === "open")
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];
  return (
    <section className="home-block">
      <Heading icon="guild" to={open.length > 1 ? "/sondages" : undefined} more={open.length + " sondages"}>
        Vie de la guilde
      </Heading>
      <div className="news">
        {polls.isPending ? (
          <Skeleton card className="min-h-24" />
        ) : poll ? (
          <Dispatch
            to={`/sondages/${poll.id}`}
            icon="vote"
            tag={poll.status === "proposals" ? "Propositions" : "Sondage"}
            sub={
              (poll.my_vote_count ? "Vote enregistré · " : "") +
              "Fin " +
              formatRemaining(poll.status === "proposals" ? poll.proposals_end : poll.votes_end)
            }
          >
            {poll.title}
          </Dispatch>
        ) : (
          <Dispatch icon="vote" to="/sondages" tag="Sondages" sub="Voir les sondages">
            {polls.isError ? "Sondages indisponibles" : "Aucun vote en cours"}
          </Dispatch>
        )}
        {bounties.isPending ? (
          <Skeleton card className="min-h-24" />
        ) : latest ? (
          <Dispatch
            icon="hunt"
            to="/primes"
            tag="Dernière prime"
            sub={`${latest.poster.display_name} · ${latest.kills.length}/${latest.max_kills} kill${latest.max_kills > 1 ? "s" : ""}`}
          >
            {latest.guild && "Guilde "}
            {latest.target}{" "}
            <span className="text-gold">
              · {rewardParts(latest.amount, latest.item_count, latest.item?.name).join(" + ")}
            </span>
          </Dispatch>
        ) : (
          <Dispatch icon="hunt" to="/primes" tag="Primes" sub="Voir les contrats">
            {bounties.isError ? "Primes indisponibles" : "Aucune prime en cours"}
          </Dispatch>
        )}
      </div>
    </section>
  );
}

function WeeklyHonors() {
  const { data, isPending, isError } = useRankings("week", "player");
  if (isPending) return <Skeleton card className="h-24" />;
  const titles = data?.titles ?? [];
  if (!titles.length)
    return (
      <div className="panel flex flex-wrap items-center gap-3 text-sm">
        <Icon name="cup" className="text-gold" />
        <p>
          {isError
            ? "Classements indisponibles"
            : "Les premiers Roxors seront dévoilés après la clôture de la semaine."}
        </p>
        <Link className="ml-auto" to="/classements">
          Classements →
        </Link>
      </div>
    );
  // Trois titres différents chaque semaine, avec un ordre stable pendant la semaine.
  const start = (Math.floor(Date.parse(titles[0].week_start) / 604800000) * 3) % titles.length;
  const featured = [...titles.slice(start), ...titles.slice(0, start)].slice(0, 3);
  return (
    <section className="home-block">
      <Heading icon="cup" to="/classements" more="Classements">
        <span>
          Roxors<span className="hidden sm:inline"> de la semaine passée</span>
        </span>
      </Heading>
      <div className="awards" aria-label={weekSpan(titles[0].week_start)}>
        {featured.map((t) => (
          <Award key={t.key} title={t} />
        ))}
      </div>
    </section>
  );
}

export function HomePage() {
  const events = useEvents();
  const [countdown] = useState(() => launchPhase(new Date()) !== "over");
  const [next, ...others] = (events.data ?? [])
    .filter((e) => e.effective_status === "planned")
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));
  return (
    <div className="guild-home">
      {events.isPending ? (
        <Skeleton card className="h-64" />
      ) : events.isError ? (
        <Card role="alert">
          Impossible de charger les sorties.{" "}
          <button className="text-gold" onClick={() => void events.refetch()}>
            Réessayer
          </button>
        </Card>
      ) : (
        <Spotlight event={next} />
      )}
      {countdown && <LaunchCountdown />}
      <div className="home-columns">
        <section className="home-block">
          <Heading icon="calendar" to="/agenda" more="Tout l’agenda">
            {others.length ? "À venir" : "Préparer la suite"}
          </Heading>
          {events.isPending ? (
            <Skeleton card className="h-52" />
          ) : (
            <div className="collection agenda-preview">
              {others.slice(0, 3).map((event) => (
                <EventRow key={event.id} event={event} compact />
              ))}
              {others.length < 2 && (
                <Link className="event-row clickable" to="/disponibilites">
                  <span className="medallion">
                    <Icon name="calendar" />
                  </span>
                  <span className="flex-1">
                    <strong>Disponibilités</strong>
                    <span className="event-meta">Trouver un créneau avec la guilde</span>
                  </span>
                  <Icon name="next" size={16} />
                </Link>
              )}
              {!others.length && (
                <Link className="event-row clickable" to="/roster">
                  <span className="medallion">
                    <Icon name="group" />
                  </span>
                  <span className="flex-1">
                    <strong>Roster de la guilde</strong>
                    <span className="event-meta">Retrouver un personnage ou un rôle</span>
                  </span>
                  <Icon name="next" size={16} />
                </Link>
              )}
            </div>
          )}
        </section>
        <GuildNews />
      </div>
      <WeeklyHonors />
    </div>
  );
}
