import { useState } from "react";
import { normalizeText as norm } from "@/lib/search";
import { Link } from "react-router";
import { SHORTCUTS, SECTIONS, visibleTabs, type NavTab } from "@/lib/navigation";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { usePrefetchPage } from "@/api/prefetch";
import { Icon } from "./Icon";
import { Input, Field } from "./ui";

const standard = ["/metiers", "/crafts", "/hv"];
function readPins(key: string) {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(key) ?? "null");
    if (Array.isArray(value)) return value.filter((s): s is string => typeof s === "string").slice(0, 4);
  } catch {
    /* Stockage indisponible */
  }
  return standard;
}

const descriptions: Record<string, string> = {
  "/roster": "Personnages et composition",
  "/membres": "Comptes et personnages",
  "/disponibilites": "Semaine type",
  "/sondages": "Votes en cours",
  "/classements": "Roxors et statistiques",
  "/wanted": "Points de vengeance",
  "/primes/comptes": "Règlements des primes",
  "/guilde": "Salons, jeu et connexion",
  "/tests": "Diagnostics du compagnon et de l’addon",
};
export function Shortcuts({ edit = false }: { edit?: boolean }) {
  const me = useCurrentUser(),
    prefetch = usePrefetchPage();
  const key = "mf.outils." + me.id;
  const [pins, setPins] = useState(() => readPins(key));
  const [warning, setWarning] = useState("");
  const [q, search] = useState("");
  const list: ReadonlyArray<readonly [NavTab, string]> = [
    ...SHORTCUTS,
    ...SECTIONS.filter((s) => s.to === "/roster" || s.to === "/primes")
      .flatMap((s) => visibleTabs(s, me.site_role))
      .filter((t) => t.to !== "/primes")
      .map((t) => [t, descriptions[t.to] ?? ""] as const),
    [{ to: "/profil?vue=discord", icon: "guild", label: "Messages Discord" }, "Alertes et préférences"],
  ];
  const visiblePins = pins.filter((h) => list.some(([t]) => t.to === h));
  const update = (to: string) => {
    const next = visiblePins.includes(to) ? visiblePins.filter((x) => x !== to) : [...visiblePins, to];
    if (next.length > 4) {
      setWarning("Quatre raccourcis maximum. Retire une étoile pour faire de la place.");
      return;
    }
    setPins(next);
    setWarning("");
    try {
      window.localStorage.setItem(key, JSON.stringify(next));
    } catch {
      setWarning("Impossible de mémoriser ces choix dans le navigateur.");
    }
  };
  const picks = visiblePins.flatMap((h) => list.filter(([t]) => t.to === h));
  const bar = (
    <div className="choices shortcut-bar">
      <span className="eyebrow">{edit ? `Épinglés · ${picks.length}/4` : "Mes raccourcis"}</span>
      {picks.map(([t]) => (
        <Link className="option" key={t.to} to={t.to}>
          {t.label}
        </Link>
      ))}
      {!edit && (
        <Link to="/plus" className="text-sm">
          Modifier
        </Link>
      )}
    </div>
  );
  if (!edit) return picks.length ? bar : null;
  const filtered = list.filter(([t, desc]) => norm(t.label + " " + desc).includes(norm(q)));
  return (
    <div className="space-y-4">
      <div className="panel space-y-4">
        <Field label="Trouver un outil">
          <Input
            type="search"
            placeholder="Recettes, points, disponibilités…"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </Field>
        {bar}
        {warning && <p role="status">{warning}</p>}
      </div>
      {!filtered.length && <p role="status">Aucun outil trouvé.</p>}
      <div className="grid gap-4 md:grid-cols-2 items-start">
        {["Atelier", "Vie de guilde"].map((title, i) => {
          const rows = filtered.filter(
            ([t]) => Number(!SECTIONS.find((s) => s.to === "/plus")?.tabs?.some((x) => x.to === t.to)) === i,
          );
          return (
            rows.length > 0 && (
              <section className="collection" key={title}>
                <h2 className="review-line sheet-title bg-surface-2">{title}</h2>
                {rows.map(([t, help]) => (
                  <div key={t.to} className="review-line">
                    <Link
                      className="flex-1 flex gap-3 items-center"
                      to={t.to}
                      onFocus={() => prefetch(t.to)}
                      onPointerEnter={() => prefetch(t.to)}
                    >
                      <span className="medallion">
                        <Icon name={t.icon} />
                      </span>
                      <span className="text-sm font-medium">
                        {t.label}
                        <small className="block text-muted">{help}</small>
                      </span>
                    </Link>
                    <button
                      className="size-11 text-gold text-2xl"
                      aria-label={"Épingler " + t.label}
                      aria-pressed={pins.includes(t.to)}
                      onClick={() => update(t.to)}
                    >
                      {pins.includes(t.to) ? "★" : "☆"}
                    </button>
                  </div>
                ))}
              </section>
            )
          );
        })}
      </div>
    </div>
  );
}
