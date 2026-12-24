import clsx from "clsx";
import { useMemo, useState } from "react";
import { parisInput, parisISO } from "@/lib/paris";
import { Link, useSearchParams } from "react-router";
import type { GuildEvent } from "@/api/client";
import { useEvents } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { EventRow } from "@/components/EventBits";
import { Card, PageTitle, Spinner, Button, Pill } from "@/components/ui";
import { EVENT_KIND_COLOR, dateKey, formatMonth, formatTime, monthGrid } from "@/lib/events";
import { WEEKDAYS_SHORT } from "@/lib/game";

type View = "list" | "month";

export function AgendaPage() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get("vue") === "mois" ? "month" : "list";
  const mineOnly = params.get("filtre") === "moi";
  const pending = params.get("filtre") === "attente";

  return (
    <>
      <PageTitle
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/disponibilites">Disponibilités</Link>
            <Link to="/agenda/nouveau" className="action action-primary">
              Nouvel événement
            </Link>
          </div>
        }
      >
        Agenda
      </PageTitle>
      <div className="choices mb-4">
        <Pill active={view === "list" && !pending && !mineOnly} onClick={() => setParams({})}>
          Liste
        </Pill>
        <Pill active={view === "month"} onClick={() => setParams({ vue: "mois" })}>
          Mois
        </Pill>
        <Pill active={pending} onClick={() => setParams({ filtre: "attente" })}>
          À confirmer
        </Pill>
        <Pill
          active={mineOnly}
          onClick={() => {
            const p = new URLSearchParams(params);
            if (mineOnly) p.delete("filtre");
            else p.set("filtre", "moi");
            setParams(p);
          }}
        >
          Mes événements
        </Pill>
      </div>
      {view === "month" ? (
        <MonthView mineOnly={mineOnly} />
      ) : (
        <ListView mineOnly={mineOnly} pending={pending} />
      )}
    </>
  );
}

function useMineFilter(mineOnly: boolean) {
  const me = useCurrentUser();
  return (event: GuildEvent) => !mineOnly || event.organizer.id === me.id || event.my_signup !== null;
}

function ListView({ mineOnly, pending }: { mineOnly: boolean; pending: boolean }) {
  const events = useEvents();
  const keep = useMineFilter(mineOnly);
  if (events.isPending) return <Spinner />;
  if (events.isError)
    return (
      <p role="alert" className="text-danger">
        Impossible de charger l’agenda.
      </p>
    );
  const list = (events.data ?? []).filter(keep).filter((e) => !pending || (e.signups_open && !e.my_signup));
  return (
    <div className="collection">
      {list.length === 0 && (
        <p className="p-4 text-sm text-muted">
          {pending ? (
            "Tout est à jour. Aucune réponse en attente."
          ) : (
            <>
              Rien de prévu. <Link to="/agenda/nouveau">Propose une sortie</Link> !
            </>
          )}
        </p>
      )}
      {list.map((event) => (
        <EventRow key={event.id} event={event} />
      ))}
    </div>
  );
}

function MonthView({ mineOnly }: { mineOnly: boolean }) {
  const [params, setParams] = useSearchParams();
  const raw = params.get("mois") ?? "";
  const [todayKey] = useState(() => parisInput(new Date()).slice(0, 10));
  const cursor = useMemo(() => {
    const date = /^20\d\d-(0[1-9]|1[0-2])$/.test(raw) ? raw : todayKey;
    return { year: +date.slice(0, 4), month: +date.slice(5, 7) - 1 };
  }, [raw, todayKey]);
  const selected = params.get("jour") ?? "";
  function chooseDay(day: string, month?: string) {
    const p = new URLSearchParams(params);
    if (day) p.set("jour", day);
    else p.delete("jour");
    if (month) p.set("mois", month);
    setParams(p, { replace: true });
  }
  const weeks = useMemo(() => monthGrid(cursor.year, cursor.month), [cursor]);
  const first = weeks[0][0];
  const afterLast = new Date(weeks.at(-1)!.at(-1)!);
  afterLast.setDate(afterLast.getDate() + 1);
  const events = useEvents({
    from: parisISO(dateKey(first) + "T00:00")!,
    to: parisISO(dateKey(afterLast) + "T00:00")!,
  });
  const keep = useMineFilter(mineOnly);

  const byDay = useMemo(() => {
    const map = new Map<string, GuildEvent[]>();
    for (const event of (events.data ?? []).filter(keep)) {
      const key = parisInput(event.starts_at).slice(0, 10);
      map.set(key, [...(map.get(key) ?? []), event]);
    }
    return map;
  }, [events.data, keep]);

  const list = [...byDay]
    .filter(([key]) =>
      selected
        ? key === selected
        : key.startsWith(dateKey(new Date(cursor.year, cursor.month, 1)).slice(0, 7)),
    )
    .flatMap(([, items]) => items);

  const shift = (delta: number) => {
    chooseDay("", dateKey(new Date(cursor.year, cursor.month + delta, 1)).slice(0, 7));
  };

  return (
    <div className="grid gap-4">
      <Card className="p-2 sm:p-4">
        <div className="mb-3 flex items-center justify-between">
          <Button className="min-w-11" variant="ghost" onClick={() => shift(-1)} aria-label="Mois précédent">
            ‹
          </Button>
          <h2 className="font-display text-lg capitalize">{formatMonth(cursor.year, cursor.month)}</h2>
          <Button className="min-w-11" variant="ghost" onClick={() => shift(1)} aria-label="Mois suivant">
            ›
          </Button>
        </div>
        <div className="grid grid-cols-7 gap-1 text-center text-xs text-muted">
          {WEEKDAYS_SHORT.map((d) => (
            <div key={d} className="py-1">
              {d}
            </div>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-1">
          {weeks.flat().map((day) => {
            const key = dateKey(day);
            const inMonth = day.getMonth() === cursor.month;
            const dayEvents = byDay.get(key) ?? [];
            return (
              <div
                key={key}
                className={clsx(
                  "rounded-md border text-xs sm:p-1 sm:min-h-20",
                  inMonth ? "border-border bg-bg/60" : "border-transparent text-muted/50",
                  key === todayKey && "border-gold/60",
                )}
              >
                <button
                  type="button"
                  aria-pressed={selected === key}
                  disabled={!dayEvents.length && key < todayKey}
                  aria-label={
                    day.toLocaleDateString("fr-FR", { dateStyle: "long" }) +
                    " · " +
                    dayEvents.length +
                    " sortie(s)"
                  }
                  onClick={() => chooseDay(selected === key ? "" : key)}
                  className={clsx(
                    "block w-full min-h-11 rounded-sm sm:min-h-7",
                    dayEvents.length && "bg-gold/15 text-gold font-semibold",
                    selected === key && "ring-1 ring-gold",
                    key === todayKey && "underline",
                  )}
                >
                  {day.getDate()}
                </button>
                <div className="hidden space-y-1 sm:block">
                  {dayEvents.map((event) => (
                    <Link
                      key={event.id}
                      to={`/agenda/${event.id}`}
                      state={{ agenda: params.toString() }}
                      title={`${formatTime(event.starts_at)} ${event.title}`}
                      className={clsx(
                        "block h-1.5 rounded hover:opacity-90 sm:h-auto sm:truncate sm:px-1 sm:py-0.5",
                        EVENT_KIND_COLOR[event.kind],
                        event.effective_status !== "planned" && "line-through opacity-50",
                      )}
                    >
                      <span className="hidden font-mono sm:inline">{formatTime(event.starts_at)} </span>
                      <span className="sr-only sm:not-sr-only">{event.title}</span>
                    </Link>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
        {events.isError && (
          <p role="alert" className="text-danger">
            Impossible de charger le mois.
          </p>
        )}
        {events.isPending && (
          <div className="mt-3 flex justify-center">
            <Spinner />
          </div>
        )}
      </Card>
      {selected && (
        <div className="between">
          {selected >= todayKey && (
            <Link to={"/agenda/nouveau?debut=" + selected + "T20:30"}>
              Organiser le {selected.split("-").reverse().join("/")} →
            </Link>
          )}
          <button className="text-gold" onClick={() => chooseDay("")}>
            Afficher tout le mois
          </button>
        </div>
      )}
      {selected && !list.length && events.isSuccess && (
        <p className="text-muted">Aucune sortie à cette date.</p>
      )}
      {list.length > 0 && (
        <div className="collection">
          {list.map((event) => (
            <EventRow key={event.id} event={event} />
          ))}
        </div>
      )}
    </div>
  );
}
