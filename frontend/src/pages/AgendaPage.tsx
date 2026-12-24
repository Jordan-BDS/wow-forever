import clsx from "clsx";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import type { GuildEvent } from "@/api/client";
import { useEvents } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { EventRow } from "@/components/EventBits";
import { Card, PageTitle, Spinner, Button, Pill } from "@/components/ui";
import { EVENT_KIND_COLOR, dateKey, formatMonth, formatTime, monthGrid } from "@/lib/events";
import { WEEKDAYS_SHORT } from "@/lib/game";

type View = "list" | "month";

export function AgendaPage() {
  const [view, setView] = useState<View>("list");
  const [mineOnly, setMineOnly] = useState(false);

  return (
    <>
      <PageTitle
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex gap-1.5">
              {(["list", "month"] as View[]).map((v) => (
                <Pill key={v} active={view === v} onClick={() => setView(v)}>
                  {v === "month" ? "Mois" : "Liste"}
                </Pill>
              ))}
            </div>
            <label className="flex min-h-11 items-center gap-1.5 text-sm text-muted">
              <input
                type="checkbox"
                checked={mineOnly}
                onChange={(e) => setMineOnly(e.target.checked)}
                className="size-4 accent-gold"
              />
              Mes événements
            </label>
            <Link to="/agenda/nouveau" className="action action-primary">
              Nouvel événement
            </Link>
          </div>
        }
      >
        Agenda
      </PageTitle>
      {view === "month" ? <MonthView mineOnly={mineOnly} /> : <ListView mineOnly={mineOnly} />}
    </>
  );
}

function useMineFilter(mineOnly: boolean) {
  const me = useCurrentUser();
  return (event: GuildEvent) => !mineOnly || event.organizer.id === me.id || event.my_signup !== null;
}

function ListView({ mineOnly }: { mineOnly: boolean }) {
  const events = useEvents();
  const keep = useMineFilter(mineOnly);
  if (events.isPending) return <Spinner />;
  if (events.isError)
    return (
      <p role="alert" className="text-danger">
        Impossible de charger l’agenda.
      </p>
    );
  const list = (events.data ?? []).filter(keep);
  return (
    <div className="collection">
      {list.length === 0 && (
        <p className="p-4 text-sm text-muted">
          Rien de prévu. <Link to="/agenda/nouveau">Propose une sortie</Link> !
        </p>
      )}
      {list.map((event) => (
        <EventRow key={event.id} event={event} />
      ))}
    </div>
  );
}

function MonthView({ mineOnly }: { mineOnly: boolean }) {
  const [cursor, setCursor] = useState(() => {
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth() };
  });
  const weeks = useMemo(() => monthGrid(cursor.year, cursor.month), [cursor]);
  const first = weeks[0][0];
  const afterLast = new Date(weeks.at(-1)!.at(-1)!);
  afterLast.setDate(afterLast.getDate() + 1);
  const events = useEvents({ from: first.toISOString(), to: afterLast.toISOString() });
  const keep = useMineFilter(mineOnly);

  const byDay = useMemo(() => {
    const map = new Map<string, GuildEvent[]>();
    for (const event of (events.data ?? []).filter(keep)) {
      const key = dateKey(new Date(event.starts_at));
      map.set(key, [...(map.get(key) ?? []), event]);
    }
    return map;
  }, [events.data, keep]);

  const [selected, setSelected] = useState("");
  const list = [...byDay]
    .filter(([key]) =>
      selected
        ? key === selected
        : key.startsWith(dateKey(new Date(cursor.year, cursor.month, 1)).slice(0, 7)),
    )
    .flatMap(([, items]) => items);
  const [todayKey] = useState(() => dateKey(new Date()));
  const shift = (delta: number) => {
    setSelected("");
    const d = new Date(cursor.year, cursor.month + delta, 1);
    setCursor({ year: d.getFullYear(), month: d.getMonth() });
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
                  disabled={!dayEvents.length}
                  aria-label={
                    day.toLocaleDateString("fr-FR", { dateStyle: "long" }) +
                    " · " +
                    dayEvents.length +
                    " sortie(s)"
                  }
                  onClick={() => setSelected(selected === key ? "" : key)}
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
        <button className="justify-self-start text-sm text-gold" onClick={() => setSelected("")}>
          Afficher tout le mois
        </button>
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
