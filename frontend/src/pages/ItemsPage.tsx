import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useDebounced } from "@/lib/useDebounced";
import { useSearchParams, Link } from "react-router";
import { DetailButton } from "@/components/DetailButton";
import { useCompact } from "@/lib/useCompact";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { useCharacters, useEquipmentSets } from "@/api/hooks";
import { SHEET_SLOTS, STAT_LABEL } from "@/lib/items";
import { api, type ItemIndex } from "@/api/client";
import { unwrap, useGameData } from "@/api/hooks";
import { Card, Input, PageTitle, Select, Spinner } from "@/components/ui";
import { WowheadLink } from "@/components/wowhead";
import { SLOT_OPTIONS, formatStats } from "@/lib/items";
import { QUALITY_COLOR, useWowheadTooltips } from "@/lib/wowhead";
import { formatDateTime } from "@/lib/game";

export function ItemsPage() {
  const gamedata = useGameData();
  const [query, setQuery] = useState("");
  const [slot, setSlot] = useState("");
  const q = useDebounced(query.trim());
  const compact = useCompact();
  const [params, setParams] = useSearchParams();
  const me = useCurrentUser(),
    characters = useCharacters();
  const [selected, setSelected] = useState<number>();
  const own = characters.data?.filter((c) => c.owner.id === me.id);
  const target =
    characters.data?.find((c) => c.id === Number(params.get("perso"))) ??
    own?.find((c) => c.is_main) ??
    own?.[0];

  const items = useQuery({
    queryKey: ["items", q, slot],
    queryFn: () =>
      unwrap(api.GET("/api/items/", { params: { query: { q, slot: slot || undefined, equippable: true } } })),
    enabled: q.length >= 2 || slot !== "",
    placeholderData: (previous) => previous,
  });
  useWowheadTooltips([items.data]);

  const run = gamedata.data?.import_run as { build?: string; imported_at?: string } | null | undefined;
  const active = items.data?.find((i) => i.id === selected) ?? (!compact ? items.data?.[0] : undefined);
  const detail = active && (
    <Card className="review-detail space-y-4">
      <div className="eyebrow">Comparaison · caractéristiques de base</div>
      <h2>{active.name}</h2>
      <label className="block space-y-1">
        <span className="block text-muted">Personnage</span>
        <Select
          value={target?.id ?? ""}
          onChange={(e) => setParams({ perso: e.target.value }, { replace: true })}
        >
          {!target && <option value="">Choisir un personnage</option>}
          {characters.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
              {c.name !== c.owner.display_name && " · " + c.owner.display_name}
            </option>
          ))}
        </Select>
      </label>
      {characters.isPending ? (
        <Spinner />
      ) : characters.isError ? (
        "Personnages indisponibles"
      ) : target ? (
        <Comparison key={target.id + ":" + active.id} character={target.id} item={active} />
      ) : (
        <Link to="/personnages">Mes personnages →</Link>
      )}
    </Card>
  );

  return (
    <>
      <PageTitle>Objets</PageTitle>
      <Card className="mb-4 grid items-end gap-3 sm:grid-cols-[1fr_auto]">
        <label className="flex-1 text-sm">
          <span className="text-muted">Nom (français ou anglais)</span>
          <Input
            value={query}
            placeholder="Ex. Lame-tonnerre, Thunderfury…"
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="text-muted">Emplacement</span>
          <Select className="block w-full" value={slot} onChange={(e) => setSlot(e.target.value)}>
            {SLOT_OPTIONS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </Select>
        </label>
      </Card>

      {items.isError ? (
        <p role="alert">Objets indisponibles.</p>
      ) : (
        !items.data &&
        !items.isFetching && (
          <p className="text-sm text-muted">
            Tape au moins deux lettres ou choisis un emplacement. Sélectionne un objet pour le comparer à ton
            équipement.
          </p>
        )
      )}
      {items.isFetching && !items.data && <Spinner />}
      {items.data &&
        (items.data.length === 0 ? (
          <Card>Aucun résultat. Essaie un autre nom ou emplacement.</Card>
        ) : (
          <div className="review-split">
            <ul className="collection divide-y divide-border">
              {items.data.map((item) => (
                <li key={item.id}>
                  <DetailButton active={active?.id === item.id} onClick={() => setSelected(item.id)}>
                    <img className="size-9 rounded" alt="" loading="lazy" src={item.icon_url} />
                    <span className="min-w-24 flex-1">
                      <span style={{ color: QUALITY_COLOR[item.quality ?? 1] }}>{item.name}</span>
                      <small className="block text-muted">
                        {item.name_en && item.name_en !== item.name && item.name_en + " · "}
                        {formatStats(item.stats as Record<string, number> | undefined)}
                      </small>
                    </span>
                    <small>
                      ilvl {item.item_level}
                      {!!item.required_level && " · niv. " + item.required_level}
                      {item.is_unique && " · unique"}
                    </small>
                  </DetailButton>
                  {compact && active?.id === item.id && detail}
                </li>
              ))}
            </ul>
            {!compact && detail}
          </div>
        ))}
      {run?.build && (
        <p className="mt-4 text-xs text-muted">
          Index importé depuis le client {run.build}
          {run.imported_at && ` le ${formatDateTime(run.imported_at)}`}. Infobulles et fiches détaillées :
          Wowhead.
        </p>
      )}
    </>
  );
}

function Comparison({ character, item }: { character: number; item: ItemIndex }) {
  const sets = useEquipmentSets(character);
  const [params, setParams] = useSearchParams();
  const set =
    sets.data?.find((s) => s.id === Number(params.get("set"))) ??
    sets.data?.find((s) => s.is_primary) ??
    sets.data?.[0];
  const choices = SHEET_SLOTS.filter((s) => s.filter.split(",").includes(item.slot));
  const [slot, setSlot] = useState(choices[0]?.key);
  const equipped = set?.slots.find((s) => s.slot === slot)?.item as ItemIndex | undefined;
  const before = equipped?.stats as Record<string, number> | undefined;
  const after = item.stats as Record<string, number> | undefined;
  const stats = [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])].filter(
    (k) => Number.isFinite(before?.[k]) || Number.isFinite(after?.[k]),
  );
  return (
    <>
      <WowheadLink kind="item" id={item.id} quality={item.quality}>
        Voir sur Wowhead ↗
      </WowheadLink>
      {sets.data && sets.data.length > 1 && (
        <Select
          className="w-full"
          aria-label="Équipement de référence"
          value={set?.id}
          onChange={(e) =>
            setParams(
              { perso: String(character), set: e.target.value },
              { replace: true, preventScrollReset: true },
            )
          }
        >
          {sets.data.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      )}
      {choices.length > 1 && (
        <Select aria-label="Emplacement à comparer" value={slot} onChange={(e) => setSlot(e.target.value)}>
          {choices.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </Select>
      )}
      {sets.isPending ? (
        <Spinner />
      ) : sets.isError ? (
        "Équipement indisponible."
      ) : !slot ? (
        "Emplacement inconnu."
      ) : !equipped ? (
        <p>
          Aucune pièce enregistrée à cet emplacement.{" "}
          <Link to={"/personnages/" + character}>Fiche du personnage →</Link>
        </p>
      ) : (
        <>
          <p>
            {set?.name} ·{" "}
            <WowheadLink kind="item" id={equipped.id} quality={equipped.quality}>
              {equipped.name}
            </WowheadLink>
          </p>
          {stats.length && before && after ? (
            <table className="w-full text-right text-sm tabular-nums">
              <thead>
                <tr>
                  <th className="text-left">Stat.</th>
                  <th>Équipé</th>
                  <th>Objet</th>
                  <th>Écart</th>
                </tr>
              </thead>
              <tbody>
                {stats.map((k) => {
                  const delta = (after[k] ?? 0) - (before[k] ?? 0);
                  return (
                    <tr key={k} className="border-t border-border">
                      <td className="py-2 text-left">{STAT_LABEL[k] ?? k}</td>
                      <td>{before[k] ?? "—"}</td>
                      <td>{after[k] ?? "—"}</td>
                      <td className={delta > 0 ? "text-success" : delta < 0 ? "text-danger" : "text-muted"}>
                        {delta > 0 ? "+" : ""}
                        {delta}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <p>Caractéristiques insuffisantes pour calculer un écart.</p>
          )}
        </>
      )}
      <p className="text-sm text-muted">
        Comparaison pièce par pièce, hors enchantements, effets, bonus de set et changements de main gauche.
      </p>
    </>
  );
}
