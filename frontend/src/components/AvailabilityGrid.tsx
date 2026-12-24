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
  evening?: boolean;
  current?: string;
  onSelect?: (key: string) => void;
}

type Props = EditableProps | HeatmapProps;

/** Grille jour × heure, cliquable (mes dispos) ou en chaleur (dispos de la guilde). */
export function AvailabilityGrid(props: Props) {
  const [selected, setSelected] = useState("");

  return (
    <div className="space-y-3">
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
          {GRID_HOURS.filter((hour) => props.mode === "edit" || !props.evening || hour >= 18).map((hour) => (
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
                          "h-11 sm:h-10 w-full rounded-sm border transition",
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
                      aria-pressed={(props.current ?? selected) === key}
                      onClick={() => {
                        setSelected(key);
                        props.onSelect?.(key);
                      }}
                      title={names.join(", ") || "Personne"}
                      className={clsx(
                        "h-11 sm:h-10 w-full rounded-sm border",
                        (props.current ?? selected) === key
                          ? "border-gold ring-1 ring-gold"
                          : "border-border",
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
