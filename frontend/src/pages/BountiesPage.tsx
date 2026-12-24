import { DetailButton } from "@/components/DetailButton";
import { useCompact } from "@/lib/useCompact";
import { Pill } from "@/components/ui";
import { Link, useSearchParams, useLocation, useNavigate } from "react-router";
import { Icon } from "@/components/Icon";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { useState, type FormEvent } from "react";
import { formatMoney } from "@/api/auctions";
import {
  rewardParts,
  useBounties,
  useCancelBounty,
  usePayBounty,
  usePostBounty,
  type Bounty,
  type BountyItem,
  type BountyDue,
  type LedgerLine,
} from "@/api/bounties";
import { api, errorMessage } from "@/api/client";
import { unwrap } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { Button, Card, Field, Input, PageTitle, PageSkeleton, Textarea } from "@/components/ui";
import { formatDateTime } from "@/lib/game";
import { useDebounced } from "@/lib/useDebounced";
import { QUALITY_COLOR } from "@/lib/wowhead";

const STATUS: Record<Bounty["status"], string> = {
  open: "En cours",
  done: "Terminée",
  cancelled: "Annulée",
};

/** Primes posées à la main : un membre met tant par kill sur un joueur ou une guilde adverse, le site compte et tient les comptes. */
export function BountiesPage() {
  const { pathname } = useLocation();
  if (pathname.replace(/\/$/, "") === "/primes/nouvelle")
    return (
      <>
        <Link className="mb-4 inline-flex items-center gap-2 text-sm" to="/primes">
          <Icon name="back" size={15} />
          Primes
        </Link>
        <PageTitle>Poser une prime</PageTitle>
        <NewBountyForm />
      </>
    );
  return (
    <>
      <PageTitle
        actions={
          <Link className="action action-primary" to="/primes/nouvelle">
            <Icon name="plus" />
            Poser une prime
          </Link>
        }
      >
        Primes
      </PageTitle>
      <BountyReport accounts={pathname.replace(/\/$/, "") === "/primes/comptes"} />
    </>
  );
}

function BountyReport({ accounts }: { accounts: boolean }) {
  const report = useBounties();
  const me = useCurrentUser();
  const [mine, setMine] = useState(false);
  const { hash } = useLocation();
  const [params, setParams] = useSearchParams();
  const compact = useCompact();
  if (report.isPending) return <PageSkeleton />;
  if (report.isError || !report.data)
    return (
      <p className="text-danger" role="alert">
        Impossible de charger les primes.
      </p>
    );
  const { bounties, ledger } = report.data;
  if (accounts) return <Accounts bounties={bounties} ledger={ledger} me={me.id} />;
  const sorted = bounties
    .filter((c) => !mine || c.poster.id === me.id)
    .sort(
      (a, b) =>
        Number(b.status === "open") - Number(a.status === "open") ||
        Date.parse(b.created_at) - Date.parse(a.created_at),
    );

  const active =
    sorted.find((c) => c.id === Number(params.get("contrat") ?? hash.replace("#prime-", ""))) ?? sorted[0];
  const card = active && <BountyCard key={active.id} bounty={active} />;
  return (
    <>
      <div className="between mb-4">
        <div className="choices">
          <Pill active={!mine} onClick={() => setMine(false)}>
            Tous
          </Pill>
          <Pill active={mine} onClick={() => setMine(true)}>
            Mes contrats
          </Pill>
        </div>
        <Link to="/primes/comptes">Mes règlements →</Link>
      </div>
      {!active ? (
        <Card>{mine ? "Tu n’as posé aucune prime." : "Aucune prime pour l’instant. Pose la première."}</Card>
      ) : (
        <div className="review-split">
          <div className="collection divide-y divide-border">
            {sorted.map((c) => (
              <div key={c.id}>
                <DetailButton
                  active={active.id === c.id}
                  onClick={() =>
                    setParams({ contrat: String(c.id) }, { replace: true, preventScrollReset: true })
                  }
                >
                  <Icon name={c.guild ? "guild" : "hunt"} />
                  <span className="min-w-20 flex-1">
                    {c.target}
                    <small className="block text-muted">
                      {c.poster.display_name} · {STATUS[c.status]}
                    </small>
                  </span>
                  <strong className="text-gold">
                    {rewardParts(c.amount, c.item_count, c.item?.name).join(" + ")} / kill
                  </strong>
                </DetailButton>
                {compact && active.id === c.id && card}
              </div>
            ))}
          </div>
          {!compact && card}
        </div>
      )}
    </>
  );
}

function dueLabel(amount: number, count: number, bounty: Bounty) {
  return [amount > 0 && formatMoney(amount), count > 0 && count + " × " + (bounty.item?.name ?? "objet")]
    .filter(Boolean)
    .join(" + ");
}

function Accounts({ bounties, ledger, me }: { bounties: Bounty[]; ledger: LedgerLine[]; me: number }) {
  const tabs = ["À verser", "À recevoir", "Réglés"] as const;
  const [tab, setTab] = useState<(typeof tabs)[number]>(tabs[0]);
  const paid = tab === "Réglés";
  const rows = bounties
    .flatMap((b) => b.dues.map((d) => ({ b, d })))
    .filter(({ b, d }) => {
      const sender = b.poster.id === me,
        recipient = d.hunter.id === me;
      return paid
        ? (sender || recipient) && (d.paid > 0 || d.items_paid > 0)
        : (tab === tabs[0] ? sender : recipient) && (d.owed > 0 || d.items_owed > 0);
    });
  return (
    <div className="space-y-4">
      <div className="choices">
        {tabs.map((t) => (
          <Pill key={t} active={t === tab} onClick={() => setTab(t)}>
            {t}
          </Pill>
        ))}
      </div>
      <p className="text-muted">
        {paid
          ? "Totaux déclarés par contrat et par chasseur."
          : "Règle la récompense en jeu avant de déclarer le paiement. Les points Wanted sont indépendants."}
      </p>
      {!rows.length ? (
        <Card>
          {paid
            ? "Aucun règlement déclaré."
            : tab === tabs[0]
              ? "Tu n’as rien à verser."
              : "Tu n’as rien à recevoir."}
        </Card>
      ) : (
        rows.map(({ b, d }) => (
          <Card key={b.id + "-" + d.hunter.id} className="space-y-2">
            <div className="between">
              <Link to={"/primes?contrat=" + b.id}>
                {b.target} · {b.poster.display_name} → {d.hunter.display_name}
              </Link>
              <strong className="text-gold">
                {paid ? dueLabel(d.paid, d.items_paid, b) : dueLabel(d.owed, d.items_owed, b)}
              </strong>
            </div>
            {!paid && b.can_pay && <Payment bounty={b} due={d} />}
          </Card>
        ))
      )}
      <details>
        <summary className="mb-3 text-gold">Soldes de la guilde</summary>
        <Ledger lines={ledger} me={me} />
      </details>
    </div>
  );
}

function Payment({ bounty, due }: { bounty: Bounty; due: BountyDue }) {
  const pay = usePayBounty();
  const [confirmed, setConfirmed] = useState<string>();
  const amount = dueLabel(due.owed, due.items_owed, bounty);
  const hunters = [
    ...new Set(
      bounty.kills.flatMap((k) =>
        k.hunters.filter((h) => h.user.id === due.hunter.id).map((h) => h.character.name),
      ),
    ),
  ];
  if (confirmed !== amount)
    return (
      <Button variant="ghost" onClick={() => setConfirmed(amount)}>
        Déclarer le paiement
      </Button>
    );
  return (
    <div className="notice basis-full space-y-3">
      <p>
        As-tu déjà remis <strong>{amount}</strong> en jeu à {due.hunter.display_name}{" "}
        {hunters.length > 0 && "(" + hunters.join(", ") + ")"} pour la prime sur {bounty.target} ?
      </p>
      <div className="choices">
        <Button
          disabled={pay.isPending}
          onClick={() =>
            pay.mutate({
              id: bounty.id,
              hunterId: due.hunter.id,
              expected: { amount: due.owed, items: due.items_owed },
            })
          }
        >
          Confirmer le paiement
        </Button>
        <Button variant="ghost" disabled={pay.isPending} onClick={() => setConfirmed(undefined)}>
          Retour
        </Button>
      </div>
      {pay.isError && (
        <p role="alert" className="text-danger">
          {errorMessage(pay.error)}
        </p>
      )}
    </div>
  );
}

/** Qui doit quoi à qui, toutes primes confondues. Les lignes qui me concernent sont en tête. */
function Ledger({ lines, me }: { lines: LedgerLine[]; me: number }) {
  if (lines.length === 0) {
    return <Card className="text-sm text-muted">Personne ne doit rien à personne.</Card>;
  }
  const mine = (line: LedgerLine) => line.from.id === me || line.to.id === me;
  const sorted = [...lines].sort((a, b) => Number(mine(b)) - Number(mine(a)));
  return (
    <Card>
      <h2 className="mb-2 font-display text-lg">Qui doit quoi à qui</h2>
      <ul className="divide-y divide-border/60 text-sm">
        {sorted.map((line) => (
          <li
            key={`${line.from.id}-${line.to.id}`}
            className={clsx("flex flex-wrap items-baseline gap-x-2 py-1.5", mine(line) && "text-gold-light")}
          >
            <span className="font-medium">{line.from.display_name}</span>
            <span className="text-muted">doit à</span>
            <span className="font-medium">{line.to.display_name}</span>
            <span className="ml-auto text-right font-mono">
              {[
                line.amount > 0 ? formatMoney(line.amount) : "",
                ...line.items.map((item) => `${item.count} × ${item.name}`),
              ]
                .filter(Boolean)
                .join(" + ")}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">
        Le paiement se fait en jeu : le commanditaire le déclare ensuite sur sa prime.
      </p>
    </Card>
  );
}

function BountyCard({ bounty }: { bounty: Bounty }) {
  const cancel = useCancelBounty();

  const reward = rewardParts(bounty.amount, bounty.item_count, bounty.item?.name).join(" + ");
  const failed = cancel.error;

  return (
    <Card
      id={"prime-" + bounty.id}
      className={clsx(
        "review-detail space-y-4 scroll-mt-5 target:border-gold",
        bounty.status !== "open" && "opacity-85",
      )}
    >
      <div className="flex flex-wrap items-center gap-3">
        <span className="medallion target">
          <Icon name={bounty.guild ? "guild" : "hunt"} size={22} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-xl">{bounty.target}</h2>
          <p className="text-xs text-muted">
            {bounty.guild ? "Guilde" : "Joueur"} · Prime de {bounty.poster.display_name} ·{" "}
            {formatDateTime(bounty.created_at)}
            {bounty.cancelled_at && " · annulée le " + formatDateTime(bounty.cancelled_at)}
          </p>
        </div>
        <div className="flex basis-full flex-wrap justify-between gap-1 sm:grid sm:basis-auto sm:text-right">
          <strong className="text-sm text-gold">{reward} par kill</strong>
          <span className="text-xs text-muted">
            {STATUS[bounty.status]} · {bounty.kills.length} / {bounty.max_kills} kill
            {bounty.max_kills > 1 ? "s" : ""}
          </span>
        </div>
      </div>
      <p className="notice">
        Plafond ·{" "}
        {rewardParts(
          bounty.amount * bounty.max_kills,
          bounty.item_count * bounty.max_kills,
          bounty.item?.name,
        ).join(" + ")}
      </p>
      <Link to="/primes/comptes">Voir les règlements →</Link>
      {bounty.note && (
        <blockquote className="border-l-2 border-gold-dark pl-3 text-sm text-muted [overflow-wrap:anywhere]">
          « {bounty.note} »
        </blockquote>
      )}
      {bounty.can_cancel && bounty.status === "open" && (
        <Button
          variant="ghost"
          className="ml-auto"
          disabled={cancel.isPending}
          onClick={() => {
            if (window.confirm("Annuler cette prime ? Les kills déjà faits restent dus."))
              cancel.mutate(bounty.id);
          }}
        >
          Annuler
        </Button>
      )}
      {bounty.dues.length > 0 && (
        <ul className="divide-y divide-border/60 text-sm">
          {bounty.dues.map((due) => {
            const owed = rewardParts(due.owed, due.items_owed, bounty.item?.name);
            const settled = owed.length === 0;
            return (
              <li key={due.hunter.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-1.5">
                <span className="font-medium">{due.hunter.display_name}</span>
                <span className="text-xs text-muted">
                  {due.kills} kill{due.kills > 1 ? "s" : ""}
                </span>
                <span className={clsx("ml-auto font-mono", settled ? "text-success" : "")}>
                  {settled
                    ? "payé"
                    : `reste ${due.owed > 0 ? formatMoney(due.owed) : ""}${
                        due.owed > 0 && due.items_owed > 0 ? " + " : ""
                      }${due.items_owed > 0 ? `${due.items_owed} × ${bounty.item?.name ?? "objet"}` : ""}`}
                </span>
                {!settled && bounty.can_pay && <Payment bounty={bounty} due={due} />}
              </li>
            );
          })}
        </ul>
      )}

      {bounty.kills.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-gold">Kills comptés · {bounty.kills.length}</summary>
          <ul className="mt-1 space-y-0.5 text-xs text-muted">
            {bounty.kills.map((kill) => (
              <li key={kill.at}>
                {formatDateTime(kill.at)}
                {bounty.guild && kill.victim ? ` · ${kill.victim}` : ""}
                {kill.zone ? ` · ${kill.zone}` : ""} · {kill.hunters.map((h) => h.character.name).join(", ")}
              </li>
            ))}
          </ul>
        </details>
      )}
      {failed != null && <p className="text-sm text-danger">{errorMessage(failed)}</p>}
    </Card>
  );
}

function NewBountyForm() {
  const navigate = useNavigate();
  const post = usePostBounty();
  const [params] = useSearchParams();
  const existing = useBounties();
  const [target, setTarget] = useState(() => (params.get("cible") ?? "").slice(0, 64));
  const [guild, setGuild] = useState(false);
  const [gold, setGold] = useState("");
  const [maxKills, setMaxKills] = useState("1");
  const [note, setNote] = useState("");
  const [item, setItem] = useState<BountyItem | null>(null);
  const [itemCount, setItemCount] = useState("1");
  const targetKey = (name: string) => name.toLowerCase().trim().replace(/\s+/g, " ");
  const duplicate = existing.data?.bounties.find(
    (b) => b.guild === guild && b.status === "open" && targetKey(b.target) === targetKey(target),
  );
  const whole = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text.trim()) : NaN);
  const goldValue = gold.trim() === "" ? 0 : whole(gold);
  const kills = whole(maxKills);
  const count = whole(itemCount);
  const ready =
    target.trim().length >= 2 &&
    Number.isFinite(goldValue) &&
    goldValue <= 100000 &&
    kills <= 100 &&
    kills >= 1 &&
    (goldValue > 0 || item != null) &&
    (item == null || (count >= 1 && count <= 1000));
  const most = rewardParts(goldValue * kills * 10000, item ? count * kills : 0, item?.name).join(" + ");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!ready) return;
    post.mutate(
      {
        target: target.trim(),
        ...(guild ? { guild: true } : {}),
        gold: goldValue,
        max_kills: kills,
        note: note.trim() || undefined,
        ...(item ? { item_id: item.id, item_count: count } : {}),
      },
      {
        onSuccess: () => navigate("/primes", { replace: true }),
      },
    );
  };

  return (
    <form className="review-split" onSubmit={submit}>
      <Card className="space-y-3">
        <div className="flex gap-2" role="group" aria-label="Cible de la prime">
          {[false, true].map((choice) => (
            <button
              key={String(choice)}
              type="button"
              aria-pressed={guild === choice}
              className="option flex-1"
              onClick={() => setGuild(choice)}
            >
              {choice ? "Une guilde" : "Un joueur"}
            </button>
          ))}
        </div>
        <Field label={guild ? "Guilde adverse (nom exact en jeu)" : "Joueur adverse (nom exact en jeu)"}>
          <Input value={target} maxLength={64} onChange={(e) => setTarget(e.target.value)} />
        </Field>
        {duplicate && (
          <p role="status" className="rounded border border-gold p-3">
            Un contrat de {duplicate.poster.display_name} vise déjà cette cible.{" "}
            <Link to={"/primes?contrat=" + duplicate.id}>Voir l’offre</Link> ou poser une prime distincte.
          </p>
        )}
        {existing.isError && <p role="alert">Vérification des autres contrats indisponible.</p>}
        {guild && (
          <p className="text-xs text-muted">
            Chaque membre abattu compte pour un kill, si l'addon du chasseur a lu sa guilde (plaque de nom,
            cible ou survol) avant le kill.
          </p>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Or par kill (po)">
            <Input
              value={gold}
              inputMode="numeric"
              placeholder="0"
              onChange={(e) => setGold(e.target.value)}
            />
          </Field>
          <Field label="Kills payés au plus">
            <Input value={maxKills} inputMode="numeric" onChange={(e) => setMaxKills(e.target.value)} />
          </Field>
        </div>
        <ItemChoice item={item} count={itemCount} onItem={setItem} onCount={setItemCount} />
        <Field label={`Mot pour la guilde (facultatif) · ${Array.from(note).length} / 200`}>
          <Textarea
            rows={3}
            placeholder="Où as-tu croisé la cible ?"
            value={note}
            onChange={(e) => setNote(Array.from(e.target.value).slice(0, 200).join(""))}
          />
        </Field>
      </Card>
      <Card className="review-detail space-y-4">
        <div className="eyebrow">Avis de recherche · {guild ? "Guilde" : "Joueur"}</div>
        <h2>{target.trim() || "Nom de la cible"}</h2>
        {ready && (
          <p>
            {rewardParts(goldValue * 10000, item ? count : 0, item?.name).join(" + ")} par kill · {kills}{" "}
            maximum
          </p>
        )}
        {note && (
          <blockquote className="border-l border-gold pl-3 whitespace-pre-wrap italic">{note}</blockquote>
        )}
        <div className="notice" aria-live="polite">
          {ready && most
            ? "Engagement maximal · " + most
            : "De 1 à 100 kills. Offre jusqu’à 100 000 po et 1 000 objets par kill."}
        </div>
        <div className="space-y-2 text-sm text-muted">
          {" "}
          <h2 className="text-xl text-text">Conditions de chasse</h2>
          <p>
            Vérifie le nom exact de la cible en jeu. Le mot pour la guilde accompagne ta prime sur le site et
            dans l’addon.
          </p>
          <p>
            Tu règles les chasseurs en jeu, puis tu déclares le paiement. Les kills déjà comptés restent dus
            en cas d’annulation.
          </p>
          <Link to="/primes/comptes">Voir mes comptes →</Link>
        </div>
        {post.error != null && <p className="text-sm text-danger">{errorMessage(post.error)}</p>}
        <Button type="submit" disabled={!ready || post.isPending}>
          <Icon name="hunt" />
          {duplicate ? "Poser une prime distincte" : "Poser la prime"}
        </Button>
      </Card>
    </form>
  );
}

/** Objets offerts par kill, en plus ou à la place de l'or : recherche dans l'index du site. */
function ItemChoice({
  item,
  count,
  onItem,
  onCount,
}: {
  item: BountyItem | null;
  count: string;
  onItem: (item: BountyItem | null) => void;
  onCount: (count: string) => void;
}) {
  const [query, setQuery] = useState("");
  const q = useDebounced(query.trim());
  const found = useQuery({
    queryKey: ["items", q, "bounty"],
    enabled: item == null && q.length >= 2,
    queryFn: () => unwrap(api.GET("/api/items/", { params: { query: { q } } })),
  });

  if (item) {
    return (
      <div className="space-y-1 text-sm">
        <span className="text-muted">Objets par kill</span>
        <div className="flex items-center gap-2">
          <Input
            value={count}
            inputMode="numeric"
            className="w-16"
            aria-label="Nombre d'objets par kill"
            onChange={(e) => onCount(e.target.value)}
          />
          <span>×</span>
          <img src={item.icon_url} alt="" className="size-6 rounded border border-border" />
          <span className="min-w-0 flex-1 truncate" style={{ color: QUALITY_COLOR[item.quality] }}>
            {item.name}
          </span>
          <Button variant="ghost" aria-label="Retirer l'objet" onClick={() => onItem(null)}>
            ✕
          </Button>
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-1">
      <Field label="Objet offert par kill (facultatif)">
        <Input value={query} placeholder="Rechercher un objet…" onChange={(e) => setQuery(e.target.value)} />
      </Field>
      {q.length >= 2 && found.data && (
        <ul className="max-h-48 overflow-y-auto rounded-sm border border-border text-sm">
          {found.data.length === 0 && <li className="px-2 py-1.5 text-muted">Aucun objet trouvé.</li>}
          {found.data.slice(0, 20).map((candidate) => (
            <li key={candidate.id}>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-2 py-1.5 text-left hover:bg-surface-2"
                onClick={() => {
                  onItem({
                    id: candidate.id,
                    name: candidate.name,
                    quality: candidate.quality ?? 1,
                    icon_url: candidate.icon_url,
                  });
                  setQuery("");
                }}
              >
                <img src={candidate.icon_url} alt="" className="size-6 rounded border border-border" />
                <span className="truncate" style={{ color: QUALITY_COLOR[candidate.quality ?? 1] }}>
                  {candidate.name}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
