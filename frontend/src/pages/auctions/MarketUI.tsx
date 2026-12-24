import { useState, type ReactNode } from "react";
import { formatMoney, type AuctionRow } from "@/api/auctions";
import { Icon } from "@/components/Icon";
import { useLocation } from "react-router";

export function Money({ copper, signed = false }: { copper: number | null; signed?: boolean }) {
  if (copper == null) return <span className="text-muted">—</span>;
  const sign = copper < 0 ? "−" : signed && copper > 0 ? "+" : "";
  const parts = formatMoney(Math.abs(copper)).split(" ");
  return (
    <span className="hv-money">
      {sign}
      {parts.map((value, i) =>
        i % 2 === 0 ? (
          <span key={parts[i + 1]}>
            {value}
            <small className={"hv-" + parts[i + 1]}> {parts[i + 1]}</small>
          </span>
        ) : null,
      )}
    </span>
  );
}
export function Picture({ url, quality }: { url: string; quality?: number }) {
  const [broken, setBroken] = useState("");
  return (
    <span aria-hidden="true" data-quality={quality} className="hv-icon">
      {url && url !== broken ? (
        <img src={url} alt="" loading="lazy" onError={() => setBroken(url)} />
      ) : (
        <Icon name="book" />
      )}
    </span>
  );
}
export function Favorite({
  active,
  name,
  onToggle,
  busy,
}: {
  active: boolean;
  name: string;
  onToggle: () => void;
  busy: boolean;
}) {
  return (
    <button
      type="button"
      className="hv-star"
      disabled={busy}
      aria-pressed={active}
      aria-label={(active ? "Retirer des favoris · " : "Ajouter aux favoris · ") + name}
      onClick={onToggle}
    >
      <Icon name="star" size={17} />
    </button>
  );
}
const variation = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1, signDisplay: "exceptZero" });
export function Delta({ row }: { row: AuctionRow }) {
  if (row.gone) return <span className="text-muted">Absent</span>;
  const v = row.change;
  return (
    <span className={v == null || v === 0 ? "text-muted" : v > 0 ? "text-success" : "text-danger"}>
      {v == null ? "—" : v === 0 ? "=" : variation.format(v) + " %"}
    </span>
  );
}
export function Paging({
  page,
  pages,
  total,
  onPage,
  unit,
}: {
  page: number;
  pages: number;
  total: number;
  onPage: (n: number) => void;
  unit: string;
}) {
  return (
    <footer className="hv-pages">
      <span role="status">
        {total.toLocaleString("fr-FR")} {unit}
        {total > 1 ? "s" : ""}
      </span>
      {pages > 1 && (
        <div>
          <button
            className="hv-action"
            aria-label="Page précédente"
            disabled={page === 1}
            onClick={() => onPage(page - 1)}
          >
            ←
          </button>
          <span>
            {page} / {pages}
          </span>
          <button
            className="hv-action"
            aria-label="Page suivante"
            disabled={page >= pages}
            onClick={() => onPage(page + 1)}
          >
            →
          </button>
        </div>
      )}
    </footer>
  );
}
export function Search({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (s: string) => void;
  placeholder: string;
}) {
  return (
    <label className="hv-search">
      <Icon name="search" size={17} />
      <input
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}
export function Back({ onClick }: { onClick: () => void }) {
  const recipe = useLocation().state?.origin === "recipe";
  return (
    <button className={recipe ? "hv-return" : "hv-back"} onClick={onClick}>
      <Icon name="back" size={17} />
      {recipe ? "Retour à la recette" : "Retour à la liste"}
    </button>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="hv-empty">{children}</div>;
}
