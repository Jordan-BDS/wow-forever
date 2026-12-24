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

type Destination = Pick<GuildEvent, "kind" | "instance">;

// Vite résout les URL à la compilation. Seul le fichier choisi par le navigateur est téléchargé.
const illustrations = import.meta.glob<string>("../assets/instances/*/*.webp", {
  eager: true,
  import: "default",
  query: "?no-inline",
});

// Point d'intérêt à garder visible dans la bannière panoramique et les petites vignettes.
const focus: Record<string, string> = {
  "hyjal-summit": "50% 23%",
  onyxia: "38% 33%",
  "blackrock-depths": "44% 25%",
  "lower-blackrock-spire": "30% 45%",
  "upper-blackrock-spire": "50% 13%",
  scholomance: "56% 35%",
  stratholme: "58% 28%",
  "blackmaw-hold": "52% 18%",
  "shapers-terrace": "50% 28%",
  camp: "44% 58%",
};

function eventArt({ kind, instance }: Destination) {
  const key = instance || "camp";
  const image = (size: "hd" | "compact" | "thumb") =>
    illustrations[`../assets/instances/${size}/${key}.webp`];
  const hd = image("hd");
  const compact = image("compact");
  const thumb = image("thumb");
  if (hd && compact && thumb) {
    return {
      hd,
      compact,
      thumb,
      position: focus[key] ?? "50% 50%",
    };
  }
  // Donjons de progression, champs de bataille et anciennes sorties.
  return {
    hd: kind === "raid" ? raid : valley,
    thumb: instance === "blackwing-lair" ? dragon : { raid, dungeon, pvp, social }[kind],
  };
}

export function EventVista({ event, preview = false }: { event: Destination; preview?: boolean }) {
  const art = eventArt(event);
  const responsive = !preview && art.compact;
  return (
    <img
      className={clsx("vista", event.kind === "pvp" && !art.compact && "hue-rotate-45")}
      alt=""
      style={{ objectPosition: art.position }}
      fetchPriority={preview ? "auto" : "high"}
      loading={preview ? "lazy" : "eager"}
      sizes={responsive ? "(max-width: 705px) 100vw, (max-width: 1180px) 68vw, 780px" : undefined}
      srcSet={responsive ? `${art.compact} 768w, ${art.hd} 1280w` : undefined}
      src={preview && art.compact ? art.compact : art.hd}
    />
  );
}

export function EventThumb({ event }: { event: Destination }) {
  const art = eventArt(event);
  return (
    <img
      className="event-thumb"
      src={art.thumb}
      style={{ objectPosition: art.position }}
      loading="lazy"
      decoding="async"
      alt=""
    />
  );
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

export function EventCapacity({ event }: { event: EventCard }) {
  return (
    <div className="capacity">
      {(event.my_signup || !event.signups_open) && <SignupBadge event={event} />}
      <strong>{confirmedLabel(event)}</strong>
      <RoleSummary event={event} />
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
