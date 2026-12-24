import { Icon } from "./Icon";
import clsx from "clsx";
import type { GameRole, PlayerClass } from "@/api/client";
import { ROLE_COLOR, ROLE_LABEL } from "@/lib/game";

/** Nom coloré à la couleur de classe (fond sombre : le blanc du prêtre reste lisible). */
/** Prénom à la couleur de classe, nom de famille en retrait : deux personnages du même prénom se distinguent. */
export function CharacterName({
  name,
  surname,
  playerClass,
  className,
}: {
  name: string;
  surname?: string | null;
  playerClass: PlayerClass | undefined;
  className?: string;
}) {
  return (
    <ClassName
      playerClass={playerClass}
      className={className}
      title={surname ? `${name} ${surname}` : undefined}
    >
      {name}
      {surname && <span className="ml-1 text-xs font-normal text-muted">{surname}</span>}
    </ClassName>
  );
}

export function ClassName({
  playerClass,
  children,
  className,
  title,
}: {
  playerClass: Pick<PlayerClass, "color"> | undefined;
  children: React.ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span className={clsx("font-medium", className)} style={{ color: playerClass?.color }} title={title}>
      {children}
    </span>
  );
}

export function ClassDot({ playerClass }: { playerClass: PlayerClass | undefined }) {
  return (
    <span
      className="inline-block size-2.5 rounded-full border border-black/30"
      style={{ background: playerClass?.color ?? "#777" }}
      title={playerClass?.name}
    />
  );
}

export function GameRoleTag({ role, muted }: { role: GameRole; muted?: boolean }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 text-xs font-semibold tracking-wide",
        muted ? "text-muted" : ROLE_COLOR[role],
      )}
    >
      <Icon name={role} size={15} />
      {ROLE_LABEL[role]}
    </span>
  );
}

export function LevelBadge({ level }: { level: number }) {
  return (
    <span
      className={clsx(
        "rounded border px-1.5 py-0.5 font-mono text-xs",
        level === 60 ? "border-gold/50 text-gold" : "border-border text-muted",
      )}
    >
      {level}
    </span>
  );
}
