import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { useCurrentUser } from "@/auth/useCurrentUser";
import {
  useAuctionHistory,
  useSetItemAlerts,
  type AuctionOverview,
  type AuctionHistory,
  type AuctionRow,
} from "@/api/auctions";
import { errorMessage } from "@/api/client";
import { Icon } from "@/components/Icon";
import { PriceHistory, TradeRecap } from "@/components/PriceChart";
import { Button, Input, Spinner } from "@/components/ui";
import { WowheadLink } from "@/components/wowhead";
import { formatDateTime } from "@/lib/game";
import { useWowheadTooltips } from "@/lib/wowhead";
import { Back, Delta, Favorite, Money, Picture } from "./MarketUI";
import { crossed } from "./marketHelpers";

const panels = { price: "Prix", listed: "Enchères", trades: "Mes échanges" };
type Panel = keyof typeof panels;

// Un lien direct ou une recherche peut placer la sélection hors de la page courante.
// Le dernier prix connu n'est pas forcément celui du dernier scan de l'hôtel.
function outsidePage(history: AuctionHistory, data: AuctionOverview): AuctionRow {
  const at = (date?: string) =>
    date ? history.points.find((p) => Date.parse(p.at) === Date.parse(date)) : undefined;
  const current = at(data.scan?.scanned_at);
  const baseline = at(data.baseline?.scanned_at);
  return {
    ...history,
    known: true,
    price: current?.price ?? null,
    listed: current ? current.listed : 0,
    gone: !current,
    previous_price: baseline?.price ?? null,
    previous_listed: baseline?.listed ?? null,
    listed_change: null,
    moved: null,
    change:
      current && baseline
        ? Math.round((1000 * (current.price - baseline.price)) / baseline.price) / 10
        : null,
  };
}

export function ItemDetail({
  itemId,
  row,
  data,
  busy,
  onFavorite,
  onBack,
}: {
  itemId: number;
  row?: AuctionRow;
  data: AuctionOverview;
  busy: boolean;
  onFavorite: (item: AuctionRow) => void;
  onBack: () => void;
}) {
  const history = useAuctionHistory(itemId, data.house, data.scan?.id);
  const h = history.data;
  const item = row ?? (h && outsidePage(h, data));
  const [panel, setPanel] = useState<Panel>("price");
  useWowheadTooltips([itemId, h]);
  const last = h?.points.at(-1);
  const reference = { prev: "Scan préc.", day: "24 h", week: "7 jours" }[data.since];
  return (
    <aside className="hv-panel hv-detail" aria-label="Fiche de l’objet">
      <Back onClick={onBack} />
      {item && (
        <>
          <div className="hv-head">
            <Picture url={item.icon_url} quality={item.quality} />
            <div>
              <h2>
                <WowheadLink kind="item" id={itemId}>
                  {item.name}
                </WowheadLink>
              </h2>
              <p className="hv-note">
                {!row && "Hors liste · "}
                {h?.category || "#" + itemId} ·{" "}
                {item.gone
                  ? "Hors vente"
                  : item.listed == null
                    ? "Nombre d’enchères inconnu"
                    : item.listed + " enchère" + (item.listed > 1 ? "s" : "")}
              </p>
            </div>
            <Favorite active={item.favorite} name={item.name} busy={busy} onToggle={() => onFavorite(item)} />
          </div>
          <div className="hv-hero">
            <div>
              {item.gone ? "Dernier prix connu" : "Prix minimum à l’unité"}
              <strong>
                <Money copper={item.gone ? (last?.price ?? item.previous_price) : item.price} />
              </strong>
            </div>
            <div>
              {item.gone ? (
                last && formatDateTime(last.at)
              ) : (
                <>
                  <b>
                    <Delta row={item} />
                  </b>
                  {item.previous_price != null ? (
                    <span title={data.baseline ? formatDateTime(data.baseline.scanned_at) : undefined}>
                      {reference} · <Money copper={item.previous_price} />
                    </span>
                  ) : (
                    "Sans référence"
                  )}
                </>
              )}
            </div>
          </div>
          <div className="hv-subnav" role="group" aria-label="Historique de l’objet">
            {(Object.keys(panels) as Panel[]).map((p) => (
              <button key={p} aria-pressed={panel === p} onClick={() => setPanel(p)}>
                {panels[p]}
              </button>
            ))}
          </div>
        </>
      )}
      {history.isError ? (
        <p className="hv-error" role="alert">
          Historique indisponible.{" "}
          <button className="hv-action" onClick={() => void history.refetch()}>
            Réessayer
          </button>
        </p>
      ) : !h || !item ? (
        <Spinner />
      ) : panel === "trades" ? (
        h.trade_summary ? (
          <TradeRecap trades={h.trades} trips={h.round_trips} summary={h.trade_summary} />
        ) : (
          <p className="hv-note">
            Aucun achat ou vente enregistré par ton addon pour cet objet. Seul ton compte voit tes échanges.
          </p>
        )
      ) : (
        <PriceHistory
          key={data.since + ":" + data.scan?.id}
          series={panel}
          from={data.baseline?.scanned_at}
          points={h.points}
          trades={h.trades}
          trips={h.round_trips}
          thresholds={{ buy: item.buy_price, sell: item.sell_price }}
        />
      )}
      {item && <Alerts row={item} />}
    </aside>
  );
}

function Alerts({ row }: { row: AuctionRow }) {
  const [editing, setEditing] = useState(false);
  const me = useCurrentUser();
  const allowed = me?.dm_enabled !== false && !me?.dm_muted_kinds?.includes("auction");
  const hit = crossed(row);
  const has = row.buy_price != null || row.sell_price != null;
  return (
    <section className="hv-alerts">
      <div>
        <h3>
          <Icon name="bell" size={15} />
          Alertes Discord
        </h3>
        <button className="hv-action" aria-expanded={editing} onClick={() => setEditing(!editing)}>
          {editing ? "Annuler" : has ? "Modifier" : "Configurer"}
        </button>
      </div>
      <div className="between text-sm">
        <span className={allowed ? "text-success" : "text-gold"}>
          {allowed ? "MP autorisés" : "MP désactivés"}
        </span>
        <Link to="/profil?vue=discord">Préférences Discord →</Link>
      </div>
      {editing ? (
        <AlertEditor row={row} onDone={() => setEditing(false)} />
      ) : (
        <>
          {has ? (
            <div className="hv-limits">
              {row.buy_price != null && (
                <span>
                  Achat ≤ <Money copper={row.buy_price} />
                </span>
              )}
              {row.sell_price != null && (
                <span>
                  Vente ≥ <Money copper={row.sell_price} />
                </span>
              )}
            </div>
          ) : (
            <p className="hv-note">Définis un seuil d’achat ou de vente pour cet objet.</p>
          )}
          {hit && (
            <p className="hv-hit">
              ✓ Seuil {hit === "Achat" ? "d’achat" : "de vente"} atteint au dernier scan
            </p>
          )}
        </>
      )}
    </section>
  );
}

type Coins = { po: string; pa: string; pc: string };

const toCoins = (copper: number | null): Coins =>
  copper == null
    ? { po: "", pa: "", pc: "" }
    : {
        po: String(Math.floor(copper / 10000) || ""),
        pa: String(Math.floor(copper / 100) % 100 || ""),
        pc: String(copper % 100 || ""),
      };

/** Null si les trois cases sont vides ou nulles : pas de seuil. */
const toCopper = (coins: Coins): number | null =>
  (Number(coins.po) || 0) * 10000 + (Number(coins.pa) || 0) * 100 + (Number(coins.pc) || 0) || null;

/** Les deux seuils d'un objet : le bot Discord écrit en MP quand le prix le plus bas en franchit un. */
function AlertEditor({ row, onDone }: { row: AuctionRow; onDone: () => void }) {
  const [buy, setBuy] = useState(toCoins(row.buy_price));
  const [sell, setSell] = useState(toCoins(row.sell_price));
  const save = useSetItemAlerts();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(
      { itemId: row.item_id, buy_price: toCopper(buy), sell_price: toCopper(sell) },
      { onSuccess: onDone },
    );
  };
  return (
    <form onSubmit={submit} className="hv-fields space-y-2 text-xs text-muted">
      <div className="between">
        <span>
          Prix actuel · <Money copper={row.gone ? null : row.price} />
        </span>
        <span>
          Seuils enregistrés · Achat <Money copper={row.buy_price} /> / Vente{" "}
          <Money copper={row.sell_price} />
        </span>
      </div>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
        <CoinsInput label="Achat au prix indiqué ou en dessous" value={buy} onChange={setBuy} />
        <CoinsInput label="Vente au prix indiqué ou au-dessus" value={sell} onChange={setSell} />
        <Button type="submit" disabled={save.isPending} className="px-3 py-1.5 text-xs">
          Enregistrer
        </Button>
      </div>
      <p>
        Les seuils ne modifient pas tes autorisations Discord. Vide un seuil pour le supprimer.
        {!row.favorite && " Enregistrer ajoute cet objet à tes favoris."}
      </p>
      {save.isError && (
        <p role="alert" className="text-danger">
          {errorMessage(save.error)}
        </p>
      )}
    </form>
  );
}

function CoinsInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: Coins;
  onChange: (value: Coins) => void;
}) {
  const units = [
    ["po", "po", 99999],
    ["pa", "pa", 99],
    ["pc", "pc", 99],
  ] as const;
  return (
    <fieldset>
      <legend className="mb-1">{label}</legend>
      <div className="flex items-center gap-1.5">
        {units.map(([key, unit, max]) => (
          <label key={key} className="flex items-center gap-1">
            <Input
              type="number"
              min={0}
              max={max}
              step={1}
              inputMode="numeric"
              value={value[key]}
              onChange={(e) => onChange({ ...value, [key]: e.target.value })}
              className={key === "po" ? "w-20 px-2 py-1 text-right" : "w-14 px-2 py-1 text-right"}
            />
            {unit}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
