import valley from "@/assets/valley.svg";
import { Icon } from "./Icon";
import { ROLE_COLOR, ROLE_LABEL, GAME_ROLES } from "@/lib/game";
import raid from "@/assets/raid.svg";
import social from "@/assets/social.svg";
import pvp from "@/assets/pvp.svg";
import dungeon from "@/assets/dungeon.svg";
import dragon from "@/assets/dragon.svg";
import clsx from "clsx";
import { Link, useLocation } from "react-router";
import type { GuildEvent, UpcomingEvent } from "@/api/client";
import { useCurrentUser } from "@/auth/useCurrentUser";
import {
  EVENT_KIND_COLOR,
  EVENT_KIND_LABEL,
  EVENT_STATUS_LABEL,
  SIGNUP_STATUS_LABEL,
  eventDay,
  confirmedLabel,
  roleNeeds,
  formatTime,
} from "@/lib/events";

type EventCard = GuildEvent | UpcomingEvent;

export function KindBadge({ kind }: { kind: GuildEvent["kind"] }) {
  return (
    <span className={clsx("rounded px-1.5 py-0.5 text-xs font-semibold", EVENT_KIND_COLOR[kind])}>
      {EVENT_KIND_LABEL[kind]}
    </span>
  );
}

export function StatusBadge({ status }: { status: GuildEvent["effective_status"] }) {
  if (status === "planned") return null;
  return (
    <span
      className={clsx(
        "rounded border px-1.5 py-0.5 text-xs",
        status === "cancelled" ? "border-danger/60 text-danger" : "border-border text-muted",
      )}
    >
      {EVENT_STATUS_LABEL[status]}
    </span>
  );
}

function eventArt(event: EventCard) {
  if (event.instance === "onyxia" || event.instance === "blackwing-lair") return dragon;
  return { raid, dungeon, pvp, social }[event.kind];
}

export function EventVista({ event }: { event: EventCard }) {
  return (
    <img
      className={clsx(
        "vista",
        event.kind === "pvp" && "hue-rotate-45",
        event.instance === "onyxia" && "-hue-rotate-15",
      )}
      alt=""
      fetchPriority="high"
      src={event.kind === "raid" ? raid : valley}
    />
  );
}
export function EventThumb({ event }: { event: EventCard }) {
  return <img className="event-thumb" src={eventArt(event)} alt="" />;
}

export function SignupBadge({ event }: { event: EventCard }) {
  const signup = event.my_signup;
  if (event.effective_status !== "planned") return <StatusBadge status={event.effective_status} />;
  if (!signup)
    return (
      <span className={clsx("flag", !event.signups_open && "flag-neutral")}>
        {event.signups_open && <Icon name="clock" size={13} />}
        {event.signups_open ? "Sans réponse" : "Inscriptions closes"}
      </span>
    );
  const confirmed = signup.status !== "absent" && signup.placement === "confirmed";
  const status = SIGNUP_STATUS_LABEL[signup.status];
  return (
    <span
      className={clsx("flag", confirmed && "flag-confirmed", signup.status === "absent" && "flag-neutral")}
    >
      {confirmed && <Icon name="check" size={14} />}
      {confirmed && signup.status === "present" ? "Confirmé" : status}
      {confirmed && signup.status !== "present" && " · confirmé"}
      {signup.placement === "bench" && " · banc"}
      {signup.placement === "unplaced" && signup.status === "present" && " · non placé"}
    </span>
  );
}

export function RoleSummary({ event, expanded = false }: { event: EventCard; expanded?: boolean }) {
  const needs = roleNeeds(event);
  return (
    <div className={expanded ? "grid gap-3" : "role-strip"}>
      {GAME_ROLES.map((role) => {
        const need = needs[role];
        const count = event.confirmed[role];
        const label = count + (need != null ? " / " + need : "");
        return (
          <div key={role}>
            <div className="flex items-center gap-1.5">
              <Icon name={role} className={ROLE_COLOR[role]} size={16} />
              <span className={expanded ? "mr-auto" : "sr-only"}>{ROLE_LABEL[role]}</span>
              <span>{expanded ? label : label.replaceAll(" ", "")}</span>
            </div>
            {expanded && need != null && need > 0 && (
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10">
                <div className="h-full bg-success" style={{ width: Math.min(count / need, 1) * 100 + "%" }} />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function EventRow({ event, compact = false }: { event: EventCard; compact?: boolean }) {
  const location = useLocation();
  const me = useCurrentUser();
  return (
    <Link
      to={`/agenda/${event.id}`}
      state={location.pathname === "/agenda" ? { agenda: location.search.slice(1) } : undefined}
      className="event-row clickable"
    >
      <EventThumb event={event} />
      <span className="min-w-0 flex-1">
        <strong className="block font-semibold">{event.title}</strong>
        <span className="event-meta">
          {eventDay(event.starts_at)} · {formatTime(event.starts_at)} · {EVENT_KIND_LABEL[event.kind]}
        </span>
        {!compact && (
          <span className="event-meta">
            {event.organizer.display_name}
            {me.id === event.organizer.id && " (toi)"}
            {event.min_level && ` · niveau ${event.min_level}+`} · {confirmedLabel(event)}
          </span>
        )}
      </span>
      <SignupBadge event={event} />
      <Icon name="next" size={16} className="hidden shrink-0 text-muted lg:block" />
    </Link>
  );
}
