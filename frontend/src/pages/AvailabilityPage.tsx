import { Link, useSearchParams } from "react-router";
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, errorMessage } from "@/api/client";
import { KEYS, useGuildAvailability, useMembers, useInvalidate, useMyAvailability } from "@/api/hooks";
import { AvailabilityGrid } from "@/components/AvailabilityGrid";
import { Card, PageTitle, PageSkeleton, Pill, Button, Select, Field } from "@/components/ui";
import { namesByCell, cellKey, cellsToSlots, slotsToCells, GRID_HOURS } from "@/lib/availability";
import { WEEKDAYS_SHORT } from "@/lib/game";
import { nextSlot } from "@/lib/paris";

export function AvailabilityPage() {
  const [params, setParams] = useSearchParams();
  const edit = params.get("vue") === "moi";
  return (
    <>
      <PageTitle
        actions={
          <div className="choices">
            <Pill active={!edit} onClick={() => setParams({})}>
              La guilde
            </Pill>
            <Pill active={edit} onClick={() => setParams({ vue: "moi" })}>
              Mes créneaux
            </Pill>
          </div>
        }
      >
        Disponibilités
      </PageTitle>
      {params.has("ok") && (
        <p role="status" className="notice mb-4">
          Disponibilités enregistrées.
        </p>
      )}
      {edit ? <Editor onSave={() => setParams({ ok: "1" }, { replace: true })} /> : <GuildWeek />}
    </>
  );
}
function GuildWeek() {
  const availability = useGuildAvailability(),
    members = useMembers();
  const [all, setAll] = useState(false);
  const [selected, select] = useState("");
  if (availability.isPending || members.isPending) return <PageSkeleton />;
  if (availability.isError || members.isError)
    return <Card role="alert">Impossible de charger les disponibilités.</Card>;
  const slots = availability.data ?? [];
  const count = new Set(slots.map((slot) => slot.user)).size;
  if (!count)
    return (
      <Card className="space-y-4 text-center">
        <h2>Qui est disponible pour la prochaine sortie ?</h2>
        <p>Aucun créneau renseigné pour le moment.</p>
        <Link className="action action-primary" to="?vue=moi">
          Ajouter mes créneaux
        </Link>
      </Card>
    );
  const names = namesByCell(slots);
  const [key] = [...names.entries()]
    .filter(([k]) => all || Number(k.split("-")[1]) >= 18)
    .sort(([a, x], [b, y]) => y.length - x.length || a.localeCompare(b))[0] ?? ["", []];
  const current = selected || key;
  const [day, hour] = current.split("-").map(Number);
  const available = names.get(current) ?? [];
  return (
    <div className="review-split">
      <Card className="space-y-3">
        <div className="between">
          <h2>
            {count} / {members.data?.filter((m) => m.is_active).length} membres
          </h2>
          <div className="choices">
            {["Soirée", "Journée"].map((x, i) => (
              <Pill
                key={x}
                active={all === !!i}
                onClick={() => {
                  setAll(!!i);
                  select("");
                }}
              >
                {x}
              </Pill>
            ))}
          </div>
        </div>
        <AvailabilityGrid
          key={String(all)}
          mode="heatmap"
          names={names}
          total={count}
          evening={!all}
          current={current}
          onSelect={select}
        />
        <div className="between text-sm text-muted">
          Heure de Paris <Link to="?vue=moi">Renseigner les miennes</Link>
        </div>
      </Card>
      <Card className="space-y-3" aria-live="polite">
        {current ? (
          <>
            <div className="eyebrow">
              {selected ? "Créneau sélectionné" : "Meilleur créneau"} · {available.length} dispo
            </div>
            <h2>
              {WEEKDAYS_SHORT[day]} · {hour} h
            </h2>
            <Link
              className="action action-primary"
              to={"/agenda/nouveau?debut=" + encodeURIComponent(nextSlot(day, hour))}
            >
              Planifier à cette heure
            </Link>
            {available.length ? (
              <ul className="divide-y divide-border">
                {available.map((n, i) => (
                  <li className="py-2" key={i}>
                    {n}
                  </li>
                ))}
              </ul>
            ) : (
              <p>Personne sur cette heure.</p>
            )}
          </>
        ) : (
          <p>Aucune disponibilité le soir. Consulte la journée complète.</p>
        )}
      </Card>
    </div>
  );
}
function Editor({ onSave }: { onSave: () => void }) {
  const mine = useMyAvailability();
  if (mine.isPending) return <PageSkeleton />;
  if (mine.isError) return <Card role="alert">Impossible de charger tes créneaux.</Card>;
  return <EditWeek initial={slotsToCells(mine.data ?? [])} onSave={onSave} />;
}
function EditWeek({ initial, onSave }: { initial: Set<string>; onSave: () => void }) {
  const invalidate = useInvalidate();
  const [cells, setCells] = useState(initial),
    [days, setDays] = useState<number[]>([]);
  const [start, setStart] = useState(20),
    [end, setEnd] = useState(23);
  const draft = new Set(cells);
  for (const d of days) for (let h = start; h < end; h++) draft.add(cellKey(d, h));
  const dirty = draft.size !== initial.size || [...draft].some((c) => !initial.has(c));
  const save = useMutation({
    mutationFn: async () => {
      const { error } = await api.PUT("/api/auth/me/availability/", { body: cellsToSlots(draft) });
      if (error) throw error;
    },
    onSuccess: async () => {
      await invalidate(KEYS.myAvailability, KEYS.guildAvailability);
      onSave();
    },
  });
  return (
    <div className="review-split">
      <Card className="space-y-4">
        <div className="eyebrow">Semaine type · heure de Paris</div>
        <h2>Quand peux-tu jouer ?</h2>
        <div className="grid grid-cols-7 gap-1 [&_.option]:px-0">
          {WEEKDAYS_SHORT.map((d, i) => (
            <Pill
              key={d}
              active={days.includes(i)}
              onClick={() => setDays(days.includes(i) ? days.filter((n) => n !== i) : [...days, i])}
            >
              {d}
            </Pill>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="De">
            <Select value={start} onChange={(e) => setStart(+e.target.value)}>
              {GRID_HOURS.map((h) => (
                <option key={h} value={h}>
                  {h} h
                </option>
              ))}
            </Select>
          </Field>
          <Field label="À">
            <Select value={end} onChange={(e) => setEnd(+e.target.value)}>
              {GRID_HOURS.map((h) => (
                <option key={h} value={h + 1}>
                  {h + 1} h
                </option>
              ))}
            </Select>
          </Field>
        </div>
        {start >= end ? (
          <p role="alert" className="text-danger">
            La fin doit suivre le début.
          </p>
        ) : (
          <Button
            variant="ghost"
            disabled={!days.length}
            onClick={() => {
              setCells(draft);
              setDays([]);
            }}
          >
            Ajouter une autre plage
          </Button>
        )}
        <div className="choices">
          <Button disabled={!dirty || save.isPending || start >= end} onClick={() => save.mutate()}>
            Enregistrer mes créneaux
          </Button>
          <Link to="/disponibilites">Annuler</Link>
        </div>
        {save.isError && <p role="alert">{errorMessage(save.error)}</p>}
        <details>
          <summary className="text-gold">Ajuster heure par heure</summary>
          <AvailabilityGrid
            mode="edit"
            cells={draft}
            onToggle={(k) => {
              const next = new Set(draft);
              if (next.has(k)) next.delete(k);
              else next.add(k);
              setCells(next);
              setDays([]);
            }}
          />
        </details>
      </Card>
      <Card className="space-y-3">
        <h2>Mes disponibilités</h2>
        <p className="text-sm text-muted">
          Visibles par la guilde. Les inscriptions aux sorties restent indépendantes.
        </p>
        <ul aria-live="polite">
          {cellsToSlots(draft).map((s) => (
            <li key={cellKey(s.weekday, s.start_hour)} className="between border-t border-border py-2">
              {WEEKDAYS_SHORT[s.weekday]} · {s.start_hour} h à {s.end_hour} h
              <button
                className="text-gold"
                onClick={() => {
                  const next = new Set(draft);
                  for (let h = s.start_hour; h < s.end_hour; h++) next.delete(cellKey(s.weekday, h));
                  setCells(next);
                  setDays([]);
                }}
              >
                Retirer
              </button>
            </li>
          ))}
        </ul>
        {!draft.size && "Aucun créneau"}
      </Card>
    </div>
  );
}
