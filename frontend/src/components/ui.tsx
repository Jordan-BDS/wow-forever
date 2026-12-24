import clsx from "clsx";
import type {
  ButtonHTMLAttributes,
  HTMLAttributes,
  InputHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";
import type { SiteRole } from "@/api/client";
import { ROLE_LABELS } from "@/lib/roles";

type Variant = "primary" | "ghost" | "danger";

export function Button({
  variant = "primary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button className={clsx("action", "action-" + variant, className)} {...props} />;
}

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx("panel", className)} {...props} />;
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={clsx(
        "w-full rounded-md border border-field bg-bg px-3 py-2 text-sm text-text placeholder:text-muted/70",
        "focus:border-gold",
        className,
      )}
      {...props}
    />
  );
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={clsx(
        "w-full rounded-md border border-field bg-bg px-3 py-2 text-sm text-text placeholder:text-muted/70",
        "focus:border-gold",
        className,
      )}
      {...props}
    />
  );
}

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={clsx(
        "max-w-full rounded-md border border-field bg-bg px-2 py-1.5 text-sm text-text focus:border-gold",
        className,
      )}
      {...props}
    />
  );
}

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1 text-sm">
      <span className="block text-muted">{label}</span>
      {children}
    </label>
  );
}

const roleStyles: Record<SiteRole, string> = {
  gm: "border-gold/60 text-gold",
  officer: "border-royal text-[#8fb0ea]",
  member: "border-border text-muted",
};

export function RoleBadge({ role }: { role: SiteRole }) {
  return (
    <span className={clsx("rounded-sm border px-1.5 py-0.5 text-xs", roleStyles[role])}>
      {ROLE_LABELS[role]}
    </span>
  );
}

export function Spinner() {
  return (
    <div
      role="status"
      aria-label="Chargement"
      className="size-6 animate-spin rounded-full border-2 border-border border-t-gold"
    />
  );
}

/** La roue seule au milieu de l'écran : avant de savoir qui est connecté, ou le temps de charger une page. */
export function PageSpinner() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <Spinner />
    </div>
  );
}

/** L'ombre d'une page le temps que ses données arrivent : un titre et trois cartes vides, à la place de la
 * roue seule. Elle n'apparaît qu'après un court délai : une réponse rapide ne fait rien clignoter. */
export function PageSkeleton() {
  return (
    <div role="status" aria-label="Chargement" className="skeleton">
      <div className="mb-6 h-9 w-64 max-w-full rounded-sm bg-surface-2/80" />
      <div className="space-y-4">
        <div className="h-24 rounded-md border border-border/60 bg-surface/70" />
        <div className="h-56 rounded-md border border-border/60 bg-surface/70" />
        <div className="h-32 rounded-md border border-border/60 bg-surface/70" />
      </div>
    </div>
  );
}

/** L'ombre d'un bloc dont le titre est déjà à l'écran (accueil) : une carte vide avec `card`, sinon une barre
 * de texte. La taille vient de `className`. Même délai et même pulsation que `PageSkeleton`. */
export function Skeleton({ card = false, className }: { card?: boolean; className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={clsx(
        "skeleton",
        card ? "rounded-md border border-border/60 bg-surface/70" : "rounded-sm bg-surface-2/80",
        className,
      )}
    />
  );
}

export { SectionLayout as PageTitle } from "./SectionLayout";

/** Filtre en pastille (périodes, groupes) : active en or, sinon discrète. */
export function Pill({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active} className="option">
      {children}
    </button>
  );
}
