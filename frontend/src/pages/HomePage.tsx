import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { rewardParts } from "@/api/bounties";
import type { UpcomingEvent } from "@/api/client";
import { activePollsQuery, highlightsQuery, upcomingEventsQuery } from "@/api/hooks";
import { useGuild } from "@/api/guild";
import { EventRow, RoleSummary, SignupBadge, EventVista } from "@/components/EventBits";
import { Icon, type IconName } from "@/components/Icon";
import { LaunchCountdown } from "@/components/LaunchCountdown";
import { TitleCards } from "@/components/TitleBadges";
import { Card, Skeleton } from "@/components/ui";
import { confirmedLabel, EVENT_KIND_LABEL, eventDay, formatTime } from "@/lib/events";
import { formatRemaining } from "@/lib/game";
import { launchPhase } from "@/lib/launch";
import city from "@/assets/bg.webp";
import { Shortcuts } from "@/components/Shortcuts";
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

function Spotlight({ event, pending }: { event?: UpcomingEvent; pending: number }) {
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
        <h1>
          {event ? (
            <Link className="text-text hover:text-gold" to={to} state={{ fromHome: true }}>
              {event.title}
            </Link>
          ) : (
            guild.data?.name || "WoW Forever"
          )}
        </h1>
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
            to={pending ? "/agenda?filtre=attente" : event ? to : "/agenda"}
            state={{ fromHome: true }}
            className="action action-ghost"
          >
            {pending
              ? pending + " à confirmer"
              : !event
                ? "Agenda"
                : event.kind === "raid"
                  ? "Voir le raid"
                  : "Voir la sortie"}{" "}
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
  const polls = useQuery(activePollsQuery);
  const highlights = useQuery(highlightsQuery);
  const open = polls.data ?? [];
  const poll = open.find((p) => !p.my_vote_count) ?? open[0];
  const latest = highlights.data?.bounty;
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
        {highlights.isPending ? (
          <Skeleton card className="min-h-24" />
        ) : latest ? (
          <Dispatch
            icon="hunt"
            to="/primes"
            tag="Dernière prime"
            sub={`${latest.poster.display_name} · ${latest.kill_count}/${latest.max_kills} kill${latest.max_kills > 1 ? "s" : ""}`}
          >
            {latest.guild && "Guilde "}
            {latest.target}{" "}
            <span className="text-gold">
              · {rewardParts(latest.amount, latest.item_count, latest.item_name ?? undefined).join(" + ")}
            </span>
          </Dispatch>
        ) : (
          <Dispatch icon="hunt" to="/primes" tag="Primes" sub="Voir les contrats">
            {highlights.isError ? "Primes indisponibles" : "Aucune prime en cours"}
          </Dispatch>
        )}
      </div>
    </section>
  );
}

function WeeklyHonors() {
  const { data, isPending, isError } = useQuery(highlightsQuery);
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
  return (
    <section className="home-block">
      <Heading icon="cup" to="/classements" more="Classements">
        <span>
          Roxors<span className="hidden sm:inline"> de la semaine passée</span>
        </span>
      </Heading>
      <TitleCards titles={titles} />
    </section>
  );
}

export function HomePage() {
  const events = useQuery(upcomingEventsQuery);
  const [countdown] = useState(() => launchPhase(new Date()) !== "over");
  const [next, ...others] = events.data ?? [];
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
        <Spotlight
          event={next}
          pending={
            next?.pending_count ?? events.data?.filter((e) => e.signups_open && !e.my_signup).length ?? 0
          }
        />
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
      <Shortcuts />
      <WeeklyHonors />
    </div>
  );
}
