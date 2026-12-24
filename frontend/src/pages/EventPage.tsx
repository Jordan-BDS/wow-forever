import { Icon } from "@/components/Icon";
import { useMutation } from "@tanstack/react-query";
import clsx from "clsx";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams, useLocation, useSearchParams } from "react-router";
import {
  api,
  errorMessage,
  type GameRole,
  type GuildEvent,
  type Placement,
  type Signup,
  type SignupStatus,
} from "@/api/client";
import { KEYS, useCharacters, useEvent, useGameData, useInvalidate } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { EventCapacity, EventVista, RoleSummary } from "@/components/EventBits";
import { ClassDot, ClassName, GameRoleTag } from "@/components/game";
import { Button, Card, Field, Input, Select, PageSkeleton, Textarea, Pill } from "@/components/ui";
import {
  PLACEMENTS,
  EVENT_KIND_LABEL,
  confirmedLabel,
  roleNeeds,
  PLACEMENT_LABEL,
  SIGNUP_STATUSES,
  SIGNUP_STATUS_LABEL,
  formatLongDate,
  formatTime,
  instancesFor,
} from "@/lib/events";
import { GAME_ROLES, ROLE_LABEL, findClass, formatDateTime, formatRemaining } from "@/lib/game";
import { parisISO, parisInput as toLocalInput } from "@/lib/paris";
import { isOfficerOrAbove } from "@/lib/roles";

export function EventPage() {
  const id = Number(useParams().id);
  const event = useEvent(id);
  if (event.isPending) return <PageSkeleton />;
  if (!event.data) return <Navigate to="/agenda" replace />;
  return <EventDetail key={event.data.id} event={event.data} />;
}

function EventDetail({ event }: { event: GuildEvent }) {
  const me = useCurrentUser();
  const navigate = useNavigate();
  const invalidate = useInvalidate();
  const gamedata = useGameData();
  const [error, setError] = useState<string | null>(null);
  const [duplicateAt, setDuplicateAt] = useState<string | null>(null);
  const canManage = event.organizer.id === me.id || isOfficerOrAbove(me.site_role);
  const refresh = () => invalidate(KEYS.events);
  const [params] = useSearchParams();
  const answering = params.has("repondre");
  const response = useRef<HTMLDivElement>(null);
  function showResponse() {
    response.current?.focus({ preventScroll: true });
    response.current?.scrollIntoView({ block: "start" });
  }
  useEffect(() => {
    if (answering) showResponse();
  }, [answering]);
  const origin = useLocation().state;
  const fromHome = origin?.fromHome === true;
  async function answered() {
    await refresh();
    if (fromHome && answering) navigate("/", { replace: true });
  }

  const [announced, setAnnounced] = useState(false);
  const announce = useMutation({
    mutationFn: async () => {
      const { error } = await api.POST("/api/events/{id}/announce/", { params: { path: { id: event.id } } });
      if (error) throw error;
    },
    onSuccess: () => setAnnounced(true),
    onError: (e) => setError(errorMessage(e)),
  });

  const toggleCancel = useMutation({
    mutationFn: async () => {
      const path =
        event.effective_status === "cancelled" ? "/api/events/{id}/restore/" : "/api/events/{id}/cancel/";
      const { error } = await api.POST(path, { params: { path: { id: event.id } } });
      if (error) throw error;
    },
    onSuccess: refresh,
    onError: (e) => setError(errorMessage(e)),
  });

  const remove = useMutation({
    mutationFn: async () => {
      const { error } = await api.DELETE("/api/events/{id}/", { params: { path: { id: event.id } } });
      if (error) throw error;
    },
    onSuccess: async () => {
      await invalidate(KEYS.events);
      navigate("/agenda");
    },
    onError: (e) => setError(errorMessage(e)),
  });

  const duplicate = useMutation({
    mutationFn: async (startsAt: string) => {
      const { data, error } = await api.POST("/api/events/{id}/duplicate/", {
        params: { path: { id: event.id } },
        body: { starts_at: parisISO(startsAt)! },
      });
      if (error || !data) throw error ?? new Error();
      return data;
    },
    onSuccess: async (copy) => {
      await invalidate(KEYS.events);
      navigate(`/agenda/${copy.id}`);
    },
    onError: (e) => setError(errorMessage(e)),
  });

  const instance = instancesFor(gamedata.data?.instances, event.kind).find((i) => i.slug === event.instance);

  return (
    <>
      <section className="spotlight event-scene event-detail mb-4">
        <EventVista event={event} />
        <div className="story">
          <div className="eyebrow">
            <Icon name="swords" /> Fiche de sortie
          </div>
          <h1>{event.title}</h1>
          <div className="spot-meta">
            <time dateTime={event.starts_at}>
              <Icon name="calendar" size={16} className="text-gold" />
              {formatLongDate(event.starts_at)} à {formatTime(event.starts_at)}
              {event.ends_at && " → " + formatTime(event.ends_at)}
            </time>
            <span>
              {EVENT_KIND_LABEL[event.kind]} {event.max_size}
            </span>
            {event.min_level && <span>Niveau {event.min_level}</span>}
          </div>
          <p className="text-xs">
            Par <Link to={`/membres/${event.organizer.id}`}>{event.organizer.display_name}</Link>
            {event.signups_open &&
              " · Clôture le " + formatDateTime(event.signup_deadline ?? event.starts_at)}
          </p>
          <div className="story-actions">
            {event.signups_open && (
              <Button type="button" onClick={showResponse}>
                <Icon name="accept" />
                {event.my_signup ? "Modifier ma réponse" : "Répondre"}
              </Button>
            )}
            <Link
              to={fromHome ? "/" : "/agenda" + (origin?.agenda ? "?" + origin.agenda : "")}
              className="action action-ghost"
            >
              <Icon name="back" size={15} />
              {fromHome ? "Accueil" : "Agenda"}
            </Link>
          </div>
        </div>
        <EventCapacity event={event} />
      </section>
      <details className="mb-3 text-sm">
        <summary className="mb-3 w-fit text-sm text-gold">
          {canManage ? "Gestion de la sortie" : "Options de la sortie"}
        </summary>
        <div className="flex flex-wrap gap-2">
          {canManage && (
            <>
              <Link to={`/agenda/${event.id}/modifier`} className="action action-ghost">
                Modifier
              </Link>
              <Button
                variant={event.effective_status === "cancelled" ? "ghost" : "danger"}
                disabled={toggleCancel.isPending}
                onClick={() => toggleCancel.mutate()}
              >
                {event.effective_status === "cancelled" ? "Rétablir" : "Annuler"}
              </Button>
              <Button
                variant="ghost"
                disabled={remove.isPending}
                onClick={() => {
                  if (
                    window.confirm(
                      "Supprimer définitivement cet événement ? Les inscriptions seront perdues et il sera retiré de Discord.",
                    )
                  )
                    remove.mutate();
                }}
              >
                Supprimer
              </Button>
              <Button
                variant="ghost"
                disabled={announce.isPending || announced}
                onClick={() => announce.mutate()}
              >
                {announced ? "Composition publiée" : "Publier sur Discord"}
              </Button>
            </>
          )}
          {(!event.instance || instance) && (
            <Button
              variant="ghost"
              onClick={() => {
                const next = new Date(event.starts_at);
                next.setDate(next.getDate() + 7);
                setDuplicateAt((v) => (v === null ? toLocalInput(next) : null));
              }}
            >
              Dupliquer
            </Button>
          )}
        </div>
      </details>
      {duplicateAt !== null && (
        <Card className="mb-4 flex flex-wrap items-end gap-3">
          <Field label="Nouvelle date de début">
            <Input
              type="datetime-local"
              value={duplicateAt}
              onChange={(e) => setDuplicateAt(e.target.value)}
            />
          </Field>
          <Button
            disabled={duplicate.isPending || !parisISO(duplicateAt)}
            onClick={() => duplicate.mutate(duplicateAt)}
          >
            Créer la copie
          </Button>
          <span className="text-xs text-muted">
            Mêmes réglages, sans les inscriptions, toi comme organisateur.
          </span>
        </Card>
      )}
      {error && <p className="mb-4 text-sm text-danger">{error}</p>}

      <div className="review-split mb-5">
        <div ref={response} tabIndex={-1} className="scroll-mt-28 space-y-2">
          <SignupWidget event={event} onChange={answered} />
        </div>
        <Card className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-lg">
              <Icon name="group" className="text-gold" />
              Composition
            </h2>
            <span className="text-xs text-muted">{confirmedLabel(event)}</span>
          </div>
          <RoleSummary event={event} expanded />
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-border pt-4 text-xs">
            {(instance || event.instance_name) && (
              <>
                <dt className="text-muted">Instance</dt>
                <dd>{instance ? `${instance.name} (${instance.size})` : event.instance_name}</dd>
              </>
            )}
            <dt className="text-muted">Inscriptions</dt>
            <dd>
              {event.signups_open
                ? `ouvertes, clôture ${formatRemaining(event.signup_deadline ?? event.starts_at)}`
                : "closes"}
              {event.signup_deadline && (
                <span className="text-muted"> ({formatDateTime(event.signup_deadline)})</span>
              )}
            </dd>
            {event.discord_url && (
              <>
                <dt className="text-muted">Discord</dt>
                <dd>
                  <a href={event.discord_url} target="_blank" rel="noreferrer" className="underline">
                    Voir dans l'onglet Événements
                  </a>
                </dd>
              </>
            )}
          </dl>
          {event.description && (
            <div className="grid gap-2">
              <h3 className="text-lg">Mot de {event.organizer.display_name}</h3>
              <p className="whitespace-pre-wrap text-muted">{event.description}</p>
            </div>
          )}
        </Card>
      </div>

      <div className="space-y-4">
        <CompositionBoard event={event} canManage={canManage} onChange={refresh} onError={setError} />
        {event.signups.length > 0 && (
          <details>
            <summary className="text-gold mb-3">
              Réponses par statut · {event.signups.length} dont{" "}
              {event.signups.filter((s) => s.status === "absent").length} absence(s)
            </summary>
            <SignupList event={event} />
          </details>
        )}
      </div>
    </>
  );
}

function SignupWidget({ event, onChange }: { event: GuildEvent; onChange: () => Promise<unknown> }) {
  const me = useCurrentUser();
  const characters = useCharacters();
  const gamedata = useGameData();
  const mine = (characters.data ?? []).filter((c) => c.owner.id === me.id);
  const eligible = mine.filter((c) => !event.min_level || (c.level ?? 1) >= event.min_level);
  const current = event.my_signup;
  const [characterId, setCharacterId] = useState<number>(current?.character.id ?? 0);
  const [role, setRole] = useState<GameRole | "">(current?.role ?? "");
  const [status, setStatus] = useState<SignupStatus>(current?.status ?? "present");
  const [comment, setComment] = useState(current?.comment ?? "");
  const [error, setError] = useState<string | null>(null);

  const character =
    eligible.find((c) => c.id === characterId) ?? eligible.find((c) => c.is_main) ?? eligible[0];
  const roles = character ? ([character.main_role, character.off_role].filter(Boolean) as GameRole[]) : [];
  const effectiveRole = roles.includes(role as GameRole) ? (role as GameRole) : roles[0];

  const [feedback, setFeedback] = useState("");
  const save = useMutation({
    mutationFn: async () => {
      if (!character || !effectiveRole) throw { detail: "Choisis un personnage." };
      const { error } = await api.POST("/api/events/{id}/signup/", {
        params: { path: { id: event.id } },
        body: { character: character.id, role: effectiveRole, status, comment },
      });
      if (error) throw error;
    },
    onSuccess: () => {
      setError(null);
      setFeedback("Réponse enregistrée.");
      return onChange();
    },
    onError: (e) => setError(errorMessage(e)),
  });

  const remove = useMutation({
    mutationFn: async () => {
      const { error } = await api.DELETE("/api/events/{id}/signup/", { params: { path: { id: event.id } } });
      if (error) throw error;
    },
    onSuccess: () => {
      setError(null);
      setFeedback("Réponse retirée.");
      return onChange();
    },
    onError: (e) => setError(errorMessage(e)),
  });

  if (!event.signups_open) {
    return (
      <Card className="text-sm text-muted">
        {current
          ? `Tu es inscrit (${SIGNUP_STATUS_LABEL[current.status]}, ${PLACEMENT_LABEL[current.placement].toLowerCase()}). Les inscriptions sont closes, vois avec l'organisateur pour changer.`
          : "Les inscriptions sont closes."}
      </Card>
    );
  }
  if (characters.isPending) return <PageSkeleton />;
  if (characters.isError)
    return (
      <Card role="alert">
        Impossible de charger tes personnages.{" "}
        <button className="text-gold" onClick={() => void characters.refetch()}>
          Réessayer
        </button>
      </Card>
    );
  if (mine.length === 0) {
    return (
      <Card className="text-sm text-muted">
        Aucun personnage synchronisé : installe l'addon et le compagnon depuis{" "}
        <Link to="/profil">ton profil</Link>, ton personnage apparaîtra ici et tu pourras t'inscrire.
      </Card>
    );
  }
  if (eligible.length === 0) {
    return (
      <Card className="text-sm text-muted">
        Aucun de tes personnages n'a le niveau requis ({event.min_level}).
      </Card>
    );
  }

  return (
    <Card>
      <h2 className="mb-4 flex items-center gap-2 text-xl">
        <Icon name="accept" className="text-gold" />
        Ta réponse
      </h2>
      <form
        className="space-y-3"
        onChange={() => setFeedback("")}
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <div className="grid gap-3 grid-cols-[minmax(0,1fr)_auto]">
          <Field label="Personnage">
            <Select
              className="w-full"
              value={character?.id}
              onChange={(e) => {
                setCharacterId(Number(e.target.value));
                setRole("");
              }}
            >
              {eligible.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({findClass(gamedata.data, c.player_class)?.name}, {c.level})
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Rôle">
            <Select
              className="w-full"
              value={effectiveRole ?? ""}
              onChange={(e) => setRole(e.target.value as GameRole)}
            >
              {GAME_ROLES.filter((r) => roles.includes(r)).map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABEL[r]}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <fieldset className="min-w-0">
          <legend className="mb-2 text-sm text-muted">Disponibilité</legend>
          <div className="flex flex-wrap gap-1.5">
            {SIGNUP_STATUSES.map((s) => (
              <Pill
                key={s}
                active={status === s}
                onClick={() => {
                  setStatus(s);
                  setFeedback("");
                }}
              >
                {SIGNUP_STATUS_LABEL[s]}
              </Pill>
            ))}
          </div>
        </fieldset>
        <Field label="Commentaire facultatif">
          <Textarea
            rows={2}
            value={comment}
            maxLength={240}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Ex. je ramène les potions"
          />
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" disabled={save.isPending || remove.isPending}>
            <Icon name="check" />
            {current ? "Modifier ma réponse" : "Envoyer ma réponse"}
          </Button>
          {current && (
            <Button
              type="button"
              variant="danger"
              disabled={remove.isPending || save.isPending}
              onClick={() => remove.mutate()}
            >
              Retirer ma réponse
            </Button>
          )}
        </div>
        {error && <p className="text-sm text-danger">{error}</p>}
        {feedback && !error && (
          <p role="status" className="text-sm text-success">
            {feedback}
          </p>
        )}
        {current && current.status !== "absent" && (
          <p className="text-xs text-muted">
            Placement · <strong>{PLACEMENT_LABEL[current.placement]}</strong>
          </p>
        )}
      </form>
    </Card>
  );
}

function CompositionBoard({
  event,
  canManage,
  onChange,
  onError,
}: {
  event: GuildEvent;
  canManage: boolean;
  onChange: () => Promise<unknown>;
  onError: (message: string) => void;
}) {
  const gamedata = useGameData();
  const [move, setMove] = useState<{ id: number; placement: Placement } | null>(null);
  const place = useMutation({
    mutationFn: async ({ signup, placement }: { signup: Signup; placement: Placement }) => {
      const { error } = await api.PATCH("/api/signups/{id}/", {
        params: { path: { id: signup.id } },
        body: { placement },
      });
      if (error) throw error;
    },
    onSuccess: async () => {
      setMove(null);
      await onChange();
    },
    onError: (e) => onError(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: async (signup: Signup) => {
      const { error } = await api.DELETE("/api/signups/{id}/", { params: { path: { id: signup.id } } });
      if (error) throw error;
    },
    onSuccess: onChange,
    onError: (e) => onError(errorMessage(e)),
  });

  const candidates = event.signups.filter((s) => s.status !== "absent");
  const needs = roleNeeds(event);
  const renderSignup = (signup: Signup) => {
    const playerClass = findClass(gamedata.data, signup.character.player_class);
    const before = event.confirmed[signup.role];
    const after = before + Number(move?.placement === "confirmed") - Number(signup.placement === "confirmed");
    return (
      <li key={signup.id} className="flex flex-wrap items-center gap-2 text-sm">
        <ClassDot playerClass={playerClass} />
        <Link to={`/personnages/${signup.character.id}`} className="truncate">
          <ClassName playerClass={playerClass}>{signup.character.name}</ClassName>
        </Link>
        <span className="font-mono text-xs text-muted">{signup.character.level}</span>
        {signup.status !== "present" && (
          <span className="text-xs text-muted">({SIGNUP_STATUS_LABEL[signup.status]})</span>
        )}
        {canManage && event.effective_status === "planned" && (
          <span className="ml-auto flex items-center gap-1">
            <Select
              value={move?.id === signup.id ? move.placement : signup.placement}
              aria-label={`Placement de ${signup.character.name}`}
              disabled={place.isPending}
              onChange={(e) =>
                setMove(
                  e.target.value === signup.placement
                    ? null
                    : { id: signup.id, placement: e.target.value as Placement },
                )
              }
              className="py-0.5 text-xs"
            >
              {PLACEMENTS.map((p) => (
                <option key={p} value={p}>
                  {PLACEMENT_LABEL[p]}
                </option>
              ))}
            </Select>
            <button
              type="button"
              aria-label="Retirer"
              className="px-1 text-xs text-muted hover:text-danger"
              onClick={() => {
                if (window.confirm(`Retirer ${signup.character.name} ?`)) remove.mutate(signup);
              }}
            >
              ✕
            </button>
          </span>
        )}
        {signup.comment && <small className="basis-full text-muted">« {signup.comment} »</small>}
        {move?.id === signup.id && canManage && event.effective_status === "planned" && (
          <div className="notice w-full space-y-2">
            <p>
              {signup.character.name} · {PLACEMENT_LABEL[move.placement]}
            </p>
            <p>
              {ROLE_LABEL[signup.role]} confirmés · {before} → {after}
              {needs[signup.role] != null && " / " + needs[signup.role]}
            </p>
            <div className="choices">
              <Button
                disabled={place.isPending}
                onClick={() => place.mutate({ signup, placement: move.placement })}
              >
                Valider
              </Button>
              <Button disabled={place.isPending} variant="ghost" onClick={() => setMove(null)}>
                Retour
              </Button>
            </div>
          </div>
        )}
      </li>
    );
  };

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="font-display text-lg">Groupes par rôle</h2>
        <span className="text-xs text-muted">
          {canManage ? "Place les candidats en confirmé ou sur le banc." : "Validée par l'organisateur."}
        </span>
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        {GAME_ROLES.map((role) => {
          const confirmed = candidates.filter((s) => s.role === role && s.placement === "confirmed");
          const waiting = candidates.filter((s) => s.role === role && s.placement === "unplaced");
          const bench = candidates.filter((s) => s.role === role && s.placement === "bench");
          const need = needs[role];
          return (
            <div key={role} className="rounded-md border border-border bg-bg/60 p-3">
              <div className="mb-2 flex items-baseline justify-between">
                <GameRoleTag role={role} />
                <span
                  className={clsx(
                    "font-mono text-sm",
                    need != null && confirmed.length >= need ? "text-success" : "text-muted",
                  )}
                >
                  {confirmed.length}
                  {need != null && ` / ${need}`}
                </span>
              </div>
              <ul className="space-y-1">{confirmed.map(renderSignup)}</ul>
              {waiting.length > 0 && (
                <>
                  <p className="mt-3 text-xs text-muted">Candidats</p>
                  <ul className="mt-1 space-y-1">{waiting.map(renderSignup)}</ul>
                </>
              )}
              {bench.length > 0 && (
                <>
                  <p className="mt-3 text-xs text-muted">Banc</p>
                  <ul className="mt-1 space-y-1 opacity-70">{bench.map(renderSignup)}</ul>
                </>
              )}
              {confirmed.length + waiting.length + bench.length === 0 && (
                <p className="text-xs text-muted">Personne</p>
              )}
            </div>
          );
        })}
      </div>
    </Card>
  );
}

function SignupList({ event }: { event: GuildEvent }) {
  if (event.signups.length === 0) return null;
  return (
    <Card>
      <h2 className="mb-3 font-display text-lg">Inscrits ({event.signups.length})</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        {SIGNUP_STATUSES.map((status) => {
          const list = event.signups.filter((s) => s.status === status);
          if (list.length === 0) return null;
          return (
            <div key={status}>
              <p className="text-xs text-muted">
                {SIGNUP_STATUS_LABEL[status]} ({list.length})
              </p>
              <ul className="mt-1 space-y-1 text-sm">
                {list.map((s) => (
                  <li key={s.id}>
                    <Link to={`/membres/${s.user.id}`} className="text-text hover:text-gold">
                      {s.user.display_name}
                    </Link>
                    <span className="text-muted">
                      {" "}
                      · {s.character.name} · {ROLE_LABEL[s.role]}
                    </span>
                    {s.comment && <span className="block text-xs text-muted">« {s.comment} »</span>}
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
