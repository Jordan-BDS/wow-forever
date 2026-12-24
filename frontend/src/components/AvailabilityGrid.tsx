import { useState } from "react";
import clsx from "clsx";
import { GRID_HOURS, cellKey } from "@/lib/availability";
import { WEEKDAYS_SHORT } from "@/lib/game";

interface EditableProps {
  mode: "edit";
  cells: Set<string>;
  onToggle: (key: string) => void;
}

interface HeatmapProps {
  mode: "heatmap";
  names: Map<string, string[]>;
  total: number;
}

type Props = EditableProps | HeatmapProps;

/** Grille jour × heure, cliquable (mes dispos) ou en chaleur (dispos de la guilde). */
export function AvailabilityGrid(props: Props) {
  const [selected, setSelected] = useState("");
  const [day, hour] = selected.split("-").map(Number);
  return (
    <div>
      {props.mode === "heatmap" && (
        <div className="mb-2 rounded-md bg-bg p-3 text-sm" role="status">
          {selected ? (
            <>
              <strong className="text-gold">
                {WEEKDAYS_SHORT[day]} · {hour}h
              </strong>{" "}
              · {props.names.get(selected)?.join(", ") || "Personne"}
            </>
          ) : (
            "Disponibilités par jour et par heure"
          )}
        </div>
      )}

      <table className="w-full table-fixed border-separate border-spacing-0.5 text-[11px] sm:text-xs">
        <thead>
          <tr>
            <th className="w-8 sm:w-12" />
            {WEEKDAYS_SHORT.map((day) => (
              <th key={day} className="py-1 font-medium text-muted">
                {day}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {GRID_HOURS.map((hour) => (
            <tr key={hour}>
              <th className="pr-1 text-right font-mono font-normal text-muted">{hour}h</th>
              {WEEKDAYS_SHORT.map((_, weekday) => {
                const key = cellKey(weekday, hour);
                if (props.mode === "edit") {
                  const on = props.cells.has(key);
                  return (
                    <td key={key} className="p-0">
                      <button
                        type="button"
                        aria-pressed={on}
                        aria-label={`${WEEKDAYS_SHORT[weekday]} ${hour}h`}
                        onClick={() => props.onToggle(key)}
                        className={clsx(
                          "h-10 sm:h-7 w-full rounded-sm border transition",
                          on ? "border-success bg-success/70" : "border-border bg-surface-2 hover:bg-border",
                        )}
                      >
                        {on && (
                          <span aria-hidden="true" className="font-bold text-bg">
                            ✓
                          </span>
                        )}
                      </button>
                    </td>
                  );
                }
                const names = props.names.get(key) ?? [];
                const ratio = props.total ? names.length / props.total : 0;
                return (
                  <td key={key} className="p-0">
                    <button
                      type="button"
                      aria-label={`${WEEKDAYS_SHORT[weekday]} ${hour}h · ${names.length} disponibles`}
                      aria-pressed={selected === key}
                      onClick={() => setSelected(key)}
                      title={names.join(", ") || "Personne"}
                      className={clsx(
                        "h-10 sm:h-7 w-full rounded-sm border",
                        selected === key ? "border-gold ring-1 ring-gold" : "border-border",
                        ratio > 0.6 && "font-semibold text-bg",
                      )}
                      style={{ background: `rgba(116, 216, 179, ${ratio * 0.89})` }}
                    >
                      {names.length || null}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
